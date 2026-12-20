"""Administrator authentication, access codes and revocable sessions."""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from pathlib import Path

from backend.errors import ApiError
from backend.storage import JsonFile

SESSION_SECONDS = 12 * 60 * 60
PASSWORD_ITERATIONS = 240_000


def parse_users(raw: str) -> dict[str, str]:
    users = {}
    for entry in filter(None, raw.split(",")):
        username, separator, password_hash = entry.partition(":")
        if not separator or not re.fullmatch(r"[A-Za-z0-9_.-]{1,50}", username) or not re.fullmatch(r"[0-9a-f]{32}\$[0-9a-f]{64}", password_hash):
            raise RuntimeError("GUANDAN_USERS 配置无效")
        users[username] = password_hash
    return users


def encode_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PASSWORD_ITERATIONS)
    return f"{salt.hex()}${digest.hex()}"


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def credential_view(item: dict) -> dict:
    return {"id": item["id"], "created": item["created"], "revoked": item["revoked"], **profile(item)}


def profile(item: dict) -> dict:
    return {"name": item["name"], "expires": item["expires"], "read_only": item.get("read_only", False)}


def active(item: dict | None) -> bool:
    return bool(item and not item["revoked"] and (item["expires"] is None or item["expires"] > time.time()))


class Access:
    def __init__(self, path: Path, users: dict[str, str]):
        self.users = users
        self.file = JsonFile(path, lambda: {"credentials": [], "sessions": {}})

    def password_matches(self, username: str, password: str) -> bool:
        try:
            salt, expected = self.users.get(username, "").split("$", 1)
            actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), PASSWORD_ITERATIONS).hex()
            return hmac.compare_digest(actual, expected)
        except ValueError:
            return False

    def session(self, token: str, admin: bool = False) -> dict | None:
        if not token:
            return None
        data = self.file.read()
        session = data["sessions"].get(token_hash(token))
        if not session or session["expires"] <= time.time() or session["admin"] != admin:
            return None
        if admin:
            password_hash = self.users.get(session["name"])
            if password_hash and session["password_version"] == token_hash(password_hash):
                return session
            return None
        item = next((c for c in data["credentials"] if c["id"] == session["credential"]), None)
        if active(item):
            return {**session, **profile(item)}
        return None

    @staticmethod
    def _start(data: dict, session: dict) -> str:
        now = time.time()
        data["sessions"] = {key: s for key, s in data["sessions"].items() if s["expires"] > now}
        token = secrets.token_urlsafe(32)
        data["sessions"][token_hash(token)] = session
        return token

    def login(self, username: str, password: str) -> str:
        if not self.password_matches(username, password):
            time.sleep(0.35)
            raise ApiError("用户名或密码错误", 401)
        with self.file.edit() as data:
            return self._start(data, {
                "admin": True, "name": username, "password_version": token_hash(self.users[username]),
                "expires": int(time.time()) + SESSION_SECONDS,
            })

    def redeem(self, code: str) -> tuple[str, int, dict]:
        digest = token_hash(re.sub(r"[\s-]", "", code).upper())
        with self.file.edit() as data:
            item = next((c for c in data["credentials"] if hmac.compare_digest(c["hash"], digest)), None)
            if not active(item):
                raise ApiError("凭证无效或已到期，请联系管理员重新开通", 401)
            expires = item["expires"] or int(time.time()) + SESSION_SECONDS
            token = self._start(data, {"admin": False, "credential": item["id"], "expires": expires})
            return token, max(1, int(expires - time.time())), profile(item)

    def logout(self, token: str) -> None:
        if token:
            with self.file.edit() as data:
                data["sessions"].pop(token_hash(token), None)

    def credentials(self) -> list[dict]:
        return [credential_view(c) for c in reversed(self.file.read()["credentials"])]

    def issue(self, name: str, hours: int | None, read_only: bool = False) -> dict:
        if not isinstance(read_only, bool):
            raise ApiError("凭证权限无效")
        name = name.strip()
        if len(name) > 40:
            raise ApiError("使用者称呼最多 40 个字")
        if hours is not None and (type(hours) is not int or not 1 <= hours <= 720):
            raise ApiError("有效时间请输入 1 到 720 之间的整数小时")
        code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(20))
        now = int(time.time())
        item = {
            "id": secrets.token_hex(12), "name": name, "hash": token_hash(code), "created": now, "read_only": read_only,
            "expires": None if hours is None else now + hours * 3600, "revoked": False,
        }
        with self.file.edit() as data:
            data["credentials"].append(item)
        return {"credential": credential_view(item), "code": "-".join(code[i:i+5] for i in range(0, 20, 5))}

    def revoke(self, credential_id: str, *, delete: bool = False) -> None:
        with self.file.edit() as data:
            item = next((c for c in data["credentials"] if c["id"] == credential_id), None)
            if not item:
                raise ApiError("凭证不存在", 404)
            if delete:
                data["credentials"].remove(item)
                data["sessions"] = {k: s for k, s in data["sessions"].items() if s.get("credential") != credential_id}
            else:
                item["revoked"] = True
