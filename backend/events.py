"""Manage persisted tournaments independently of HTTP and authentication."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from backend.errors import ApiError
from backend.storage import JsonFile
from backend.tournament import advance_round, create_tournament, public_state, save_results


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_state(store: dict, tournament_id: object) -> tuple[int, dict]:
    try:
        number = int(tournament_id)
    except (TypeError, ValueError) as error:
        raise ApiError("赛事编号无效") from error
    state = store["tournaments"].get(str(number))
    if state is None:
        raise ApiError("赛事不存在", 404)
    return number, state


def tournament_summaries(store: dict) -> list[dict]:
    summaries = []
    for state in store["tournaments"].values():
        tournament = state["tournament"]
        current = tournament["rounds"][-1]
        summaries.append(
            {
                "id": tournament["id"],
                "name": tournament["name"],
                "status": tournament["status"],
                "teams": len(tournament["teams"]),
                "round": current["number"],
                "rounds_total": tournament["rounds_total"],
                "updated_at": tournament["updated_at"],
            }
        )
    return sorted(summaries, key=lambda item: item["updated_at"], reverse=True)


class Events:
    def __init__(self, path: Path, legacy: Path | None = None):
        self.file = JsonFile(path, lambda: {"next_id": 1, "tournaments": {}})
        if not path.exists() and legacy and legacy.exists():
            state = json.loads(legacy.read_text(encoding="utf-8"))
            with self.file.edit() as store:
                self._insert(store, state)

    @staticmethod
    def _insert(store: dict, state: dict) -> None:
        number = store["next_id"]
        stamp = now_iso()
        state["tournament"].update(id=number, created_at=stamp, updated_at=stamp)
        store["tournaments"][str(number)] = state
        store["next_id"] += 1

    def summaries(self) -> list[dict]:
        return tournament_summaries(self.file.read())

    def get(self, number) -> dict:
        return get_state(self.file.read(), number)[1]

    def state(self, number=None) -> dict:
        store = self.file.read()
        if number is None:
            items = tournament_summaries(store)
            if not items:
                return public_state(None)
            number = items[0]["id"]
        return public_state(get_state(store, number)[1])

    def create(self, payload: dict) -> dict:
        state = create_tournament(payload)
        with self.file.edit() as store:
            self._insert(store, state)
        return {**public_state(state), "id": state["tournament"]["id"]}

    def update_round(self, number, results=None, *, advance=False) -> dict:
        with self.file.edit() as store:
            number, state = get_state(store, number)
            if advance:
                advance_round(state)
            else:
                save_results(state, results)
            state["tournament"]["updated_at"] = now_iso()
        return {**public_state(state), "id": number}

    def delete(self, number: int) -> list[dict]:
        with self.file.edit() as store:
            if store["tournaments"].pop(str(number), None) is None:
                raise ApiError("赛事不存在", 404)
        return tournament_summaries(store)
