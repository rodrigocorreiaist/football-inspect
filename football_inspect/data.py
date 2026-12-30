"""Read StatsBomb Open Data and derive player-level match summaries."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import pandas as pd

from football_inspect.expected_threat import ExpectedThreatModel, fit_expected_threat
from football_inspect.pitch import attacking_directions, location_cell, normalize_location


def _read_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def _identifier(value: Any) -> int | None:
    if isinstance(value, dict):
        value = next(
            (
                value[key]
                for key in ("id", "player_id", "team_id", "competition_id", "season_id", "match_id")
                if key in value
            ),
            None,
        )
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _position_label(player: dict[str, Any]) -> str:
    positions = player.get("positions") or []
    for position in positions:
        if position.get("position"):
            return str(position["position"])
    return ""


def _is_starter(player: dict[str, Any]) -> bool:
    for position in player.get("positions") or []:
        reason = str(position.get("start_reason") or "").casefold()
        start = str(position.get("from") or "")
        if reason == "starting xi" or start in {"00:00:00.000", "00:00:00"}:
            return True
    return False


def _event_clock(event: dict[str, Any]) -> float:
    return float(event.get("minute") or 0) + float(event.get("second") or 0) / 60


def _event_type(event: dict[str, Any]) -> str:
    return str((event.get("type") or {}).get("name") or "")


def process_match(
    match: dict[str, Any],
    events: list[dict[str, Any]],
    lineups: list[dict[str, Any]],
    expected_threat: ExpectedThreatModel | None = None,
) -> list[dict[str, Any]]:
    """Return one per-player row for a match using StatsBomb lineups/events."""
    players: dict[int, dict[str, Any]] = {}
    active: set[int] = set()

    for team in lineups:
        team_info = team.get("team")
        team_id = _identifier(team.get("team_id") or team_info)
        team_name = str(
            team.get("team_name")
            or (team_info.get("name") if isinstance(team_info, dict) else team_info)
            or "Unknown team"
        )
        for player in team.get("lineup") or []:
            player_id = _identifier(player.get("player_id"))
            if player_id is None:
                continue
            players[player_id] = {
                "player_id": player_id,
                "player_name": str(player.get("player_name") or f"Player {player_id}"),
                "team": team_name,
                "team_id": team_id,
                "position": _position_label(player),
                "starter": _is_starter(player),
                "appeared": _is_starter(player),
            }
            if players[player_id]["starter"]:
                active.add(player_id)

    # Some Open Data lineup files lack position start metadata. Use the
    # Starting XI event as the canonical fallback when available.
    for event in events:
        if _event_type(event) != "Starting XI":
            continue
        team_name = str((event.get("team") or {}).get("name") or "Unknown team")
        for player in (event.get("tactics") or {}).get("lineup") or []:
            player_id = _identifier(player.get("player"))
            if player_id is None:
                continue
            info = players.setdefault(
                player_id,
                {
                    "player_id": player_id,
                    "player_name": str((player.get("player") or {}).get("name") or f"Player {player_id}"),
                    "team": team_name,
                    "team_id": _identifier((event.get("team") or {}).get("id")),
                    "position": str((player.get("position") or {}).get("name") or ""),
                    "starter": True,
                    "appeared": True,
                },
            )
            info["starter"] = True
            info["appeared"] = True
            active.add(player_id)

    counters: dict[int, dict[str, int | float]] = defaultdict(
        lambda: {
            "progressive_passes": 0,
            "progressive_carries": 0,
            "pressured_passes": 0,
            "pressured_passes_completed": 0,
            "xt_added": 0.0,
            "possession_chains": 0,
            "possession_chains_to_shot": 0,
        }
    )
    match_end = max((_event_clock(event) for event in events), default=0.0)
    entries = {player_id: 0.0 for player_id in active}
    played_minutes: dict[int, float] = defaultdict(float)
    map_actions: dict[int, list[dict[str, Any]]] = defaultdict(list)
    directions = attacking_directions(events)

    chains_by_player: dict[tuple[Any, int], set[int]] = defaultdict(set)
    shot_chains: set[tuple[Any, int]] = set()
    involved_action_types = {"Pass", "Carry", "Dribble", "Shot"}
    for event in events:
        possession_id = event.get("possession")
        possession_team_id = _identifier(event.get("possession_team"))
        team_id = _identifier(event.get("team"))
        if possession_id is None or possession_team_id is None:
            continue
        chain_key = (possession_id, possession_team_id)
        if _event_type(event) == "Shot":
            shot_chains.add(chain_key)
        player_id = _identifier(event.get("player"))
        if (
            player_id is not None
            and team_id == possession_team_id
            and _event_type(event) in involved_action_types
        ):
            chains_by_player[chain_key].add(player_id)

    for chain_key, player_ids in chains_by_player.items():
        for player_id in player_ids:
            counters[player_id]["possession_chains"] += 1
            counters[player_id]["possession_chains_to_shot"] += int(chain_key in shot_chains)

    team_pressure_counts: dict[int, dict[str, int]] = defaultdict(
        lambda: {"total": 0, "attacking_third": 0}
    )
    for event in events:
        if (
            _event_type(event) != "Pressure"
            or not isinstance(event.get("location"), list)
            or len(event["location"]) < 2
        ):
            continue
        team_id = _identifier(event.get("team"))
        if team_id is None:
            continue
        period = int(event.get("period") or 0)
        direction = directions.get((team_id, period), 1)
        attacking_x, _ = normalize_location(event["location"], direction)
        team_pressure_counts[team_id]["total"] += 1
        team_pressure_counts[team_id]["attacking_third"] += int(attacking_x >= 80)

    for event in sorted(events, key=lambda item: (int(item.get("period") or 0), _event_clock(item))):
        event_type = _event_type(event)
        player_id = _identifier(event.get("player"))
        clock = _event_clock(event)

        if player_id is not None and player_id not in players:
            players[player_id] = {
                "player_id": player_id,
                "player_name": str((event.get("player") or {}).get("name") or f"Player {player_id}"),
                "team": str((event.get("team") or {}).get("name") or "Unknown team"),
                "team_id": _identifier(event.get("team")),
                "position": "",
                "starter": False,
                "appeared": False,
            }

        if event_type == "Substitution":
            if player_id is not None and player_id in active:
                played_minutes[player_id] += max(0.0, clock - entries[player_id])
                active.remove(player_id)
            replacement_id = _identifier((event.get("substitution") or {}).get("replacement"))
            if replacement_id is not None:
                replacement = (event.get("substitution") or {}).get("replacement") or {}
                if replacement_id not in players:
                    players[replacement_id] = {
                        "player_id": replacement_id,
                        "player_name": str(replacement.get("name") or f"Player {replacement_id}"),
                        "team": str((event.get("team") or {}).get("name") or "Unknown team"),
                        "team_id": _identifier(event.get("team")),
                        "position": "",
                        "starter": False,
                        "appeared": False,
                    }
                players[replacement_id]["appeared"] = True
                active.add(replacement_id)
                entries[replacement_id] = clock
            continue

        if player_id is not None and event.get("player_off") and player_id in active:
            played_minutes[player_id] += max(0.0, clock - entries[player_id])
            active.remove(player_id)

        if player_id is None:
            continue
        stats = counters[player_id]
        location = event.get("location")
        team_id = _identifier(event.get("team"))
        period = int(event.get("period") or 0)
        direction = directions.get((team_id, period), 1) if team_id is not None else 1
        end_location = None
        successful_move = False
        progressive = False
        threat_delta = 0.0

        if event_type == "Pass":
            pass_data = event.get("pass") or {}
            end_location = pass_data.get("end_location")
            successful_move = pass_data.get("outcome") is None
            if event.get("under_pressure"):
                stats["pressured_passes"] += 1
                stats["pressured_passes_completed"] += int(successful_move)
            if (
                successful_move
                and isinstance(location, list)
                and len(location) >= 2
                and isinstance(end_location, list)
                and len(end_location) >= 2
                and team_id is not None
            ):
                start_x, _ = normalize_location(location, direction)
                end_x, _ = normalize_location(end_location, direction)
                progressive = end_x - start_x >= 15
                if progressive:
                    stats["progressive_passes"] += 1
        elif event_type == "Carry":
            end_location = (event.get("carry") or {}).get("end_location")
            successful_move = isinstance(end_location, list)
            if (
                successful_move
                and isinstance(location, list)
                and len(location) >= 2
                and isinstance(end_location, list)
                and len(end_location) >= 2
                and team_id is not None
            ):
                start_x, _ = normalize_location(location, direction)
                end_x, _ = normalize_location(end_location, direction)
                progressive = end_x - start_x >= 15
            if progressive:
                stats["progressive_carries"] += 1

        if (
            successful_move
            and expected_threat is not None
            and isinstance(location, list)
            and len(location) >= 2
            and isinstance(end_location, list)
            and len(end_location) >= 2
        ):
            threat_delta = float(
                expected_threat.values[location_cell(end_location, direction)]
                - expected_threat.values[location_cell(location, direction)]
            )
            stats["xt_added"] += threat_delta

        if (
            player_id is not None
            and isinstance(location, list)
            and len(location) >= 2
            and event_type in {"Pass", "Carry", "Pressure", "Shot"}
        ):
            start_x, start_y = normalize_location(location, direction)
            end_x = end_y = None
            if isinstance(end_location, list) and len(end_location) >= 2:
                end_x, end_y = normalize_location(end_location, direction)
            shot_outcome = (event.get("shot") or {}).get("outcome") or {}
            map_actions[player_id].append(
                {
                    "type": event_type,
                    "x": start_x,
                    "y": start_y,
                    "end_x": end_x,
                    "end_y": end_y,
                    "progressive": progressive,
                    "successful": successful_move,
                    "under_pressure": bool(event.get("under_pressure")),
                    "xT_added": threat_delta if successful_move else 0.0,
                    "is_goal": shot_outcome.get("name") == "Goal",
                    "match_date": match.get("match_date"),
                }
            )

    for player_id in active:
        played_minutes[player_id] += max(0.0, match_end - entries[player_id])

    match_id = _identifier(match.get("match_id"))
    date = match.get("match_date")
    rows = []
    for player_id, player in players.items():
        stat = counters[player_id]
        player_team_id = player.get("team_id")
        team_pressure = team_pressure_counts.get(player_team_id, {})
        pressure_total = team_pressure.get("total", 0)
        high_press_share = (
            team_pressure.get("attacking_third", 0) / pressure_total * 100
            if player["appeared"] and pressure_total
            else float("nan")
        )
        rows.append(
            {
                **player,
                "match_id": match_id,
                "match_date": date,
                "minutes": played_minutes[player_id],
                "team_pressures_attacking_third_pct": high_press_share,
                "actions": map_actions[player_id],
                **stat,
            }
        )
    return rows


def available_competitions(data_dir: str | Path) -> list[dict[str, Any]]:
    """Discover competition-season pairs represented by local match files."""
    root = Path(data_dir)
    match_files = sorted((root / "matches").glob("**/*.json"))
    if not match_files:
        return []

    names: dict[tuple[int, int], tuple[str, str]] = {}
    competition_file = root / "competitions.json"
    if competition_file.exists():
        for item in _read_json(competition_file):
            comp_id = _identifier(item.get("competition_id"))
            season_id = _identifier(item.get("season_id"))
            if comp_id is not None and season_id is not None:
                names[(comp_id, season_id)] = (
                    str(item.get("competition_name") or f"Competition {comp_id}"),
                    str(item.get("season_name") or f"Season {season_id}"),
                )

    found: dict[tuple[int, int], dict[str, Any]] = {}
    for path in match_files:
        for match in _read_json(path):
            competition = match.get("competition") or {}
            season = match.get("season") or {}
            comp_id = _identifier(competition)
            season_id = _identifier(season)
            if comp_id is None or season_id is None:
                continue
            comp_name, season_name = names.get(
                (comp_id, season_id),
                (
                    str(
                        competition.get("name")
                        or competition.get("competition_name")
                        or f"Competition {comp_id}"
                    ),
                    str(season.get("name") or season.get("season_name") or f"Season {season_id}"),
                ),
            )
            found[(comp_id, season_id)] = {
                "competition_id": comp_id,
                "season_id": season_id,
                "competition_name": comp_name,
                "season_name": season_name,
            }
    return sorted(
        found.values(),
        key=lambda item: (item["competition_name"], item["season_name"]),
    )


def load_player_match_data(
    data_dir: str | Path, competition_id: int, season_id: int
) -> tuple[pd.DataFrame, int, ExpectedThreatModel]:
    """Load a competition-season, fit its xT model, and return player rows."""
    root = Path(data_dir)
    matches_path = root / "matches" / str(competition_id) / f"{season_id}.json"
    if not matches_path.exists():
        raise FileNotFoundError(f"Match list not found: {matches_path}")
    matches = _read_json(matches_path)
    selected = [
        match
        for match in matches
        if _identifier(match.get("competition")) == competition_id
        and _identifier(match.get("season")) == season_id
    ]
    if not selected:
        raise ValueError("The selected match file contains no matches for this competition and season.")

    match_files: list[tuple[dict[str, Any], Path, Path]] = []
    missing: list[str] = []
    for match in selected:
        match_id = _identifier(match.get("match_id"))
        if match_id is None:
            continue
        events_path = root / "events" / f"{match_id}.json"
        lineups_path = root / "lineups" / f"{match_id}.json"
        if not events_path.exists():
            missing.append(f"events/{match_id}.json")
            continue
        if not lineups_path.exists():
            missing.append(f"lineups/{match_id}.json")
            continue
        match_files.append((match, events_path, lineups_path))
    if missing:
        sample = ", ".join(missing[:5])
        more = f" and {len(missing) - 5} more" if len(missing) > 5 else ""
        raise FileNotFoundError(f"Missing required local files: {sample}{more}")
    if not match_files:
        raise ValueError("No player data could be derived from the selected matches.")

    def event_sets():
        for _, events_path, _ in match_files:
            yield _read_json(events_path)

    # Read event files once to fit xT, then again match-by-match to keep peak
    # memory bounded for full competition-season downloads.
    expected_threat = fit_expected_threat(event_sets())
    rows: list[dict[str, Any]] = []
    for match, events_path, lineups_path in match_files:
        rows.extend(
            process_match(
                match,
                _read_json(events_path),
                _read_json(lineups_path),
                expected_threat,
            )
        )
    if not rows:
        raise ValueError("No player data could be derived from the selected matches.")
    return pd.DataFrame(rows), len(selected), expected_threat
