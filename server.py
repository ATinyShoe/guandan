#!/usr/bin/env python3
"""掼蛋积分编排器：零依赖、本地运行、JSON 持久化。"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
from getpass import getpass
import zipfile
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, quote, urlparse

from backend.access import Access, SESSION_SECONDS, encode_password, parse_users
from backend.errors import ApiError
from backend.events import Events
from backend.storage import JsonFile
from backend.excel_export import export_xlsx
from backend.tournament import advance_round, create_tournament, score_match

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
PUBLIC_FILES = {
    "/": ("index.html", "text/html"),
    "/index.html": ("index.html", "text/html"),
    "/admin": ("admin.html", "text/html"),
    "/admin/": ("admin.html", "text/html"),
    **{f"/js/{name}.js": (f"js/{name}.js", "text/javascript")
       for name in ("theme", "app", "views", "admin", "offline")},
    **{f"/css/{name}.css": (f"css/{name}.css", "text/css")
       for name in ("theme", "app", "admin")},
}


class GuandanServer(ThreadingHTTPServer):
    def __init__(self, address, data_file: Path, users: dict[str, str], secure_cookie=False):
        legacy = ROOT / "tournament.json" if data_file == ROOT / "tournaments.json" else None
        self.events = Events(data_file, legacy)
        self.access = Access(data_file.with_name("access.json"), users)
        self.secure_cookie = secure_cookie
        super().__init__(address, Handler)


class Handler(BaseHTTPRequestHandler):
    server: GuandanServer
    server_version = "GuandanSwiss/2.0"

    def log_message(self, format: str, *args) -> None:
        print(f"{self.address_string()} - {format % args}")

    def send_bytes(self, body: bytes, content_type: str, status: int = 200, headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, payload: dict, status: int = 200, headers: dict[str, str] | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_bytes(body, "application/json; charset=utf-8", status, headers)

    def read_json(self) -> dict:
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            raise ApiError("请求必须使用 JSON 格式", 415)
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise ApiError("请求长度无效") from error
        if not 0 < length <= 1_000_000:
            raise ApiError("请求内容为空或过大")
        try:
            payload = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError) as error:
            raise ApiError("请求不是有效的 JSON") from error
        if not isinstance(payload, dict):
            raise ApiError("请求格式无效")
        return payload

    def token(self, admin=False) -> str:
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        morsel = cookie.get("guandan_admin" if admin else "guandan_session")
        return morsel.value if morsel else ""

    def set_session(self, token: str, seconds: int, *, admin=False, profile=None) -> None:
        name = "guandan_admin" if admin else "guandan_session"
        secure = "; Secure" if self.server.secure_cookie else ""
        cookie = f"{name}={token}; Path=/; Max-Age={seconds}; HttpOnly; SameSite=Strict{secure}"
        self.send_json({"authenticated": bool(token), **(profile or {})}, headers={"Set-Cookie": cookie})

    def require_session(self, admin=False, *, write=False) -> None:
        session = self.server.access.session(self.token(admin), admin)
        if not session:
            raise ApiError("请先登录管理员账号" if admin else "请先登录", 401)
        if write and session["read_only"]:
            raise ApiError("只读凭证不能修改赛事", 403)

    def dispatch(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if self.command in {"GET", "HEAD"}:
                self.get(path, parse_qs(parsed.query).get("id", [None])[0])
            elif self.command == "POST":
                self.post(path, self.read_json())
            elif self.command == "DELETE":
                self.require_session(write=True)
                match = re.fullmatch(r"/api/tournaments/(\d+)", path)
                if not match:
                    raise ApiError("接口不存在", 404)
                self.send_json({"tournaments": self.server.events.delete(int(match.group(1)))})
        except ApiError as error:
            self.send_json({"error": str(error)}, error.status)
        except Exception as error:
            print(f"Unhandled error: {error}")
            self.send_json({"error": "服务器处理失败"}, 500)

    do_GET = do_POST = do_DELETE = dispatch

    def do_HEAD(self) -> None:
        if urlparse(self.path).path not in PUBLIC_FILES:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        self.dispatch()

    def get(self, path: str, number: str | None) -> None:
        access, events = self.server.access, self.server.events
        if path in PUBLIC_FILES:
            filename, mime = PUBLIC_FILES[path]
            self.send_bytes((WEB / filename).read_bytes(), f"{mime}; charset=utf-8")
        elif path == "/api/admin/session":
            self.send_json({"authenticated": bool(access.session(self.token(True), admin=True))})
        elif path.startswith("/api/admin/"):
            self.require_session(admin=True)
            if path != "/api/admin/credentials":
                raise ApiError("接口不存在", 404)
            self.send_json({"credentials": access.credentials()})
        elif path == "/api/session":
            session = access.session(self.token()) or {}
            self.send_json({"authenticated": bool(session), "name": session.get("name"), "expires": session.get("expires"), "read_only": session.get("read_only", False)})
        else:
            if path.startswith("/api/"):
                self.require_session()
            if path == "/api/tournaments":
                self.send_json({"tournaments": events.summaries()})
            elif path == "/api/state":
                self.send_json(events.state(number))
            elif path == "/api/export":
                state = events.get(number)
                filename = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", state["tournament"]["name"]).strip("-") or "guandan"
                disposition = f"attachment; filename=guandan-results.xlsx; filename*=UTF-8''{quote(filename + '-成绩表.xlsx')}"
                self.send_bytes(export_xlsx(state), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                headers={"Content-Disposition": disposition})
            else:
                raise ApiError("接口不存在", 404)

    def post(self, path: str, payload: dict) -> None:
        access, events = self.server.access, self.server.events
        if path == "/api/login":
            token = access.login(str(payload.get("username", "")), str(payload.get("password", "")))
            self.set_session(token, SESSION_SECONDS, admin=True)
        elif path == "/api/access":
            token, seconds, profile = access.redeem(str(payload.get("code", "")))
            self.set_session(token, seconds, profile=profile)
        elif path in {"/api/logout", "/api/admin/logout"}:
            admin = path == "/api/admin/logout"
            if admin:
                self.require_session(admin=True)
            access.logout(self.token(admin))
            self.set_session("", 0, admin=admin)
        elif path.startswith("/api/admin/"):
            self.require_session(admin=True)
            if path == "/api/admin/credentials":
                self.send_json(access.issue(
                    str(payload.get("name", "")), payload.get("hours", 12), payload.get("read_only", False)
                ))
            elif path in {"/api/admin/revoke", "/api/admin/delete"}:
                access.revoke(payload.get("id"), delete=path == "/api/admin/delete")
                self.send_json({"ok": True})
            else:
                raise ApiError("接口不存在", 404)
        else:
            self.require_session(write=True)
            if path in {"/api/tournaments", "/api/tournament"}:
                self.send_json(events.create(payload))
            elif path == "/api/round/results":
                self.send_json(events.update_round(payload.get("tournament_id"), payload.get("results")))
            elif path == "/api/round/next":
                self.send_json(events.update_round(payload.get("tournament_id"), advance=True))
            else:
                raise ApiError("接口不存在", 404)


def self_check() -> None:
    state = create_tournament(
        {
            "name": "自检赛",
            "rounds_total": 3,
            "first_pairing": "adjacent",
            "teams": [{"name": name, "players": ""} for name in "ABCDEFGH"],
        }
    )
    first = state["tournament"]["rounds"][0]
    assert [(m["home"], m["away"]) for m in first["matches"]] == [(1, 2), (3, 4), (5, 6), (7, 8)]
    for index, match in enumerate(first["matches"]):
        match.update(result="home" if index < 2 else "away", delta=index + 1)
    advance_round(state)
    seen = set()
    for round_ in state["tournament"]["rounds"]:
        for match in round_["matches"]:
            pair = frozenset((match["home"], match["away"]))
            assert pair not in seen
            seen.add(pair)
    assert score_match("draw", 0) == ((1, 13, 0), (1, 13, 0))
    assert score_match("home", 13) == ((2, 26, 13), (0, 0, -13))

    odd = create_tournament(
        {
            "name": "单数队自检",
            "rounds_total": 3,
            "first_pairing": "adjacent",
            "teams": [{"name": f"队伍{number}", "players": ""} for number in range(1, 6)],
        }
    )
    byes, odd_seen = [], set()
    for round_number in range(1, 4):
        round_ = odd["tournament"]["rounds"][-1]
        byes.append(round_["bye"])
        for match in round_["matches"]:
            pair = frozenset((match["home"], match["away"]))
            assert pair not in odd_seen
            odd_seen.add(pair)
            match.update(result="home", delta=1)
        if round_number < 3:
            advance_round(odd)
    assert len(set(byes)) == 3
    workbook = export_xlsx(odd)
    with zipfile.ZipFile(io.BytesIO(workbook)) as archive:
        assert {"xl/worksheets/sheet1.xml", "xl/worksheets/sheet2.xml"} <= set(archive.namelist())
    encoded = encode_password("secret")
    with TemporaryDirectory() as directory:
        access = Access(Path(directory) / "access.json", parse_users(f"one:{encoded},two:{encoded}"))
        assert access.password_matches("one", "secret") and not access.password_matches("one", "wrong")
        token = access.login("two", "secret")
        assert access.session(token, admin=True)["name"] == "two"
        access.logout(token)
        assert access.session(token, admin=True) is None
    print("自检通过：计分、排名、编排、Excel 导出、多用户登录均正常")


def admin_users(path: Path) -> dict[str, str]:
    users = parse_users(os.environ.get("GUANDAN_USERS", ""))
    if users:
        return users
    if os.environ.get("GUANDAN_ADMIN_PASSWORD_HASH"):
        return {os.environ.get("GUANDAN_ADMIN_USER", "admin"): os.environ["GUANDAN_ADMIN_PASSWORD_HASH"]}

    accounts = JsonFile(path, dict)
    if path.exists():
        return accounts.read()
    if not sys.stdin.isatty():
        raise SystemExit("请先在交互式终端启动一次以创建管理员，或配置 GUANDAN_USERS。")
    username = input("首次启动，设置管理员账号 [admin]：").strip() or "admin"
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,50}", username):
        raise SystemExit("账号限 1～50 位英文字母、数字、点、下划线或短横线。")
    password = getpass("管理员密码（至少 8 位）：")
    if len(password) < 8 or password != getpass("再次输入密码："):
        raise SystemExit("密码过短或两次输入不一致，请重新启动。")
    with accounts.edit() as users:
        users[username] = encode_password(password)
    return users


def main() -> None:
    parser = argparse.ArgumentParser(description="掼蛋积分编排器")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        self_check()
        return
    legacy = any((ROOT / name).exists() for name in ("tournaments.json", "tournament.json", "access.json"))
    default_dir = ROOT if legacy else ROOT / "data"
    data_file = Path(os.environ.get("GUANDAN_DATA_FILE", default_dir / "tournaments.json"))
    users = admin_users(data_file.with_name("admins.json"))
    server = GuandanServer(("127.0.0.1", args.port), data_file, users, os.environ.get("GUANDAN_SECURE_COOKIE") == "1")
    print(f"管理员入口：http://127.0.0.1:{args.port}/admin")
    print(f"掼蛋积分编排器已启动：http://127.0.0.1:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
