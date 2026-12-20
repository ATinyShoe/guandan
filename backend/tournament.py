"""Tournament rules, Swiss pairings and round transitions."""

from __future__ import annotations

import random
from functools import lru_cache

from backend.errors import ApiError


def score_match(result: str, delta: int) -> tuple[tuple[float, int, int], tuple[float, int, int]]:
    """返回主客双方的（场分、级差分、级差）。"""
    if result == "draw":
        if delta != 0:
            raise ApiError("平局的级差必须为 0")
        return (1, 13, 0), (1, 13, 0)
    if result not in {"home", "away"} or not 1 <= delta <= 13:
        raise ApiError("胜负局的级差须为 1～13")
    winner = (2, min(13 + delta, 26), delta)
    loser = (0, max(13 - delta, 0), -delta)
    return (winner, loser) if result == "home" else (loser, winner)


def standings(state: dict) -> list[dict]:
    tournament = state["tournament"]
    teams = tournament["teams"]
    stats = {
        team["id"]: {
            "id": team["id"],
            "name": team["name"],
            "players": team["players"],
            "seed": team["seed"],
            "previous_rank": team["previous_rank"],
            "match_points": 0.0,
            "level_points": 0,
            "level_diff": 0,
            "wins": 0,
            "draws": 0,
            "losses": 0,
            "byes": 0,
            "opponents": [],
        }
        for team in teams
    }
    direct: dict[frozenset[int], str] = {}

    for round_ in tournament["rounds"]:
        if round_["bye"] is not None:
            bye = stats[round_["bye"]]
            bye["match_points"] += 1.5
            bye["level_points"] += 17
            bye["level_diff"] += 17
            bye["byes"] += 1
        for match in round_["matches"]:
            if match["result"] is None:
                continue
            home, away = stats[match["home"]], stats[match["away"]]
            home_score, away_score = score_match(match["result"], match["delta"])
            for stat, score in ((home, home_score), (away, away_score)):
                stat["match_points"] += score[0]
                stat["level_points"] += score[1]
                stat["level_diff"] += score[2]
            home["opponents"].append(away["id"])
            away["opponents"].append(home["id"])
            if match["result"] == "draw":
                home["draws"] += 1
                away["draws"] += 1
                direct[frozenset((home["id"], away["id"]))] = "draw"
            else:
                winner, loser = (home, away) if match["result"] == "home" else (away, home)
                winner["wins"] += 1
                loser["losses"] += 1
                direct[frozenset((home["id"], away["id"]))] = str(winner["id"])

    for stat in stats.values():
        stat["opponent_points"] = sum(stats[opponent]["match_points"] for opponent in stat["opponents"])

    ordered: list[dict] = []
    point_groups: dict[float, list[dict]] = {}
    for stat in stats.values():
        point_groups.setdefault(stat["match_points"], []).append(stat)
    for match_points in sorted(point_groups, reverse=True):
        group = point_groups[match_points]
        two_team_tie = len(group) == 2
        opponent_id = {group[0]["id"]: group[1]["id"], group[1]["id"]: group[0]["id"]} if two_team_tie else {}

        def tie_key(stat: dict) -> tuple:
            head_to_head = 0
            if two_team_tie:
                winner = direct.get(frozenset((stat["id"], opponent_id[stat["id"]])))
                head_to_head = 1 if winner == str(stat["id"]) else (-1 if winner not in {None, "draw"} else 0)
            return (
                -stat["level_points"],
                -head_to_head,
                -stat["wins"],
                -stat["draws"],
                -stat["level_diff"],
                -stat["opponent_points"],
                stat["previous_rank"],
                stat["seed"],
            )

        ordered.extend(sorted(group, key=tie_key))

    for rank, stat in enumerate(ordered, 1):
        stat["rank"] = rank
    return ordered


def opponent_map(state: dict) -> dict[int, set[int]]:
    result = {team["id"]: set() for team in state["tournament"]["teams"]}
    for round_ in state["tournament"]["rounds"]:
        for match in round_["matches"]:
            result[match["home"]].add(match["away"])
            result[match["away"]].add(match["home"])
    return result


def find_pairs(ids: list[int], scores: dict[int, float], ranks: dict[int, int], opponents: dict[int, set[int]]) -> list[tuple[int, int]] | None:
    """优先同分、邻近排名，并通过回溯保证不重复相遇。"""

    @lru_cache(maxsize=None)
    def solve(remaining: tuple[int, ...]) -> tuple[tuple[int, int], ...] | None:
        if not remaining:
            return ()
        first = remaining[0]
        candidates = [team for team in remaining[1:] if team not in opponents[first]]
        candidates.sort(key=lambda team: (abs(scores[first] - scores[team]), abs(ranks[first] - ranks[team]), ranks[team]))
        for second in candidates:
            rest = tuple(team for team in remaining[1:] if team != second)
            tail = solve(rest)
            if tail is not None:
                return ((first, second),) + tail
        return None

    return list(result) if (result := solve(tuple(ids))) is not None else None


def make_round(state: dict) -> dict:
    tournament = state["tournament"]
    number = len(tournament["rounds"]) + 1
    current = standings(state)
    ids = [item["id"] for item in current]
    scores = {item["id"]: item["match_points"] for item in current}
    ranks = {item["id"]: item["rank"] for item in current}
    opponents = opponent_map(state)
    bye = None

    if number == 1 and tournament["first_pairing"] == "random":
        random.SystemRandom().shuffle(ids)

    if len(ids) % 2:
        bye_counts = {item["id"]: item["byes"] for item in current}
        candidates = [team_id for team_id in reversed(ids) if bye_counts[team_id] == 0]
        pairs = None
        for candidate in candidates:
            remaining = [team_id for team_id in ids if team_id != candidate]
            if number == 1 and tournament["first_pairing"] == "adjacent":
                candidate_pairs = list(zip(remaining[::2], remaining[1::2]))
            else:
                candidate_pairs = find_pairs(remaining, scores, ranks, opponents)
            if candidate_pairs is not None:
                bye, pairs = candidate, candidate_pairs
                break
    elif number == 1 and tournament["first_pairing"] == "adjacent":
        pairs = list(zip(ids[::2], ids[1::2]))
    else:
        pairs = find_pairs(ids, scores, ranks, opponents)

    if pairs is None:
        raise ApiError("在不重复交手的条件下无法完成本轮编排，请减少总轮数", 409)

    normalized = []
    for table, (one, two) in enumerate(pairs, 1):
        home, away = (min(one, two), max(one, two)) if number % 2 else (max(one, two), min(one, two))
        normalized.append({"table": table, "home": home, "away": away, "result": None, "delta": None})
    return {"number": number, "bye": bye, "matches": normalized}


def create_tournament(payload: dict) -> dict:
    name = str(payload.get("name", "")).strip()
    rounds_total = payload.get("rounds_total")
    first_pairing = payload.get("first_pairing", "adjacent")
    raw_teams = payload.get("teams")
    if not name or len(name) > 60:
        raise ApiError("比赛名称须为 1～60 个字符")
    if not isinstance(raw_teams, list) or not 2 <= len(raw_teams) <= 128:
        raise ApiError("参赛队数量须为 2～128 支")
    if not isinstance(rounds_total, int):
        raise ApiError("请填写正确的比赛轮数")
    max_rounds = len(raw_teams) if len(raw_teams) % 2 else len(raw_teams) - 1
    if not 1 <= rounds_total <= min(15, max_rounds):
        raise ApiError(f"为保证不重复交手，本次比赛最多可设 {min(15, max_rounds)} 轮")
    if first_pairing not in {"adjacent", "random"}:
        raise ApiError("首轮编排方式无效")

    teams, names = [], set()
    for index, raw in enumerate(raw_teams, 1):
        team_name = str(raw.get("name", "")).strip()
        players = str(raw.get("players", "")).strip()
        if not team_name or len(team_name) > 30:
            raise ApiError(f"第 {index} 支队伍名称须为 1～30 个字符")
        if team_name in names:
            raise ApiError(f"队名“{team_name}”重复")
        if len(players) > 60:
            raise ApiError(f"“{team_name}”的队员信息过长")
        names.add(team_name)
        teams.append({"id": index, "name": team_name, "players": players, "seed": index, "previous_rank": index})

    state = {
        "tournament": {
            "name": name,
            "rounds_total": rounds_total,
            "first_pairing": first_pairing,
            "status": "running",
            "teams": teams,
            "rounds": [],
        }
    }
    state["tournament"]["rounds"].append(make_round(state))
    return state


def public_state(state: dict | None) -> dict:
    return {"tournament": None, "standings": []} if state is None else {"tournament": state["tournament"], "standings": standings(state)}


def current_round(state: dict) -> dict:
    tournament = state["tournament"]
    if tournament["status"] != "running":
        raise ApiError("该比赛已经结束", 409)
    return tournament["rounds"][-1]


def save_results(state: dict, submitted: list[dict]) -> None:
    current = current_round(state)
    if not isinstance(submitted, list) or len(submitted) != len(current["matches"]):
        raise ApiError("请完整提交本轮全部牌桌成绩")
    if any(not isinstance(item, dict) or type(item.get("table")) is not int for item in submitted):
        raise ApiError("牌桌成绩缺失或重复")
    by_table = {item["table"]: item for item in submitted}
    if set(by_table) != {match["table"] for match in current["matches"]}:
        raise ApiError("牌桌成绩缺失或重复")
    for match in current["matches"]:
        item = by_table[match["table"]]
        result, delta = item.get("result"), item.get("delta")
        if not isinstance(delta, int):
            raise ApiError(f"第 {match['table']} 桌级差无效")
        score_match(result, delta)
    for match in current["matches"]:
        item = by_table[match["table"]]
        match.update(result=item["result"], delta=item["delta"])


def advance_round(state: dict) -> None:
    tournament = state["tournament"]
    current = current_round(state)
    if any(match["result"] is None for match in current["matches"]):
        raise ApiError("请先保存本轮全部成绩", 409)
    if current["number"] >= tournament["rounds_total"]:
        tournament["status"] = "finished"
    else:
        for item in standings(state):
            next(team for team in tournament["teams"] if team["id"] == item["id"])["previous_rank"] = item["rank"]
        tournament["rounds"].append(make_round(state))
