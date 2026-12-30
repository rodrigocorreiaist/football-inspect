"""StatsBomb pitch coordinates and attacking-direction normalization."""

from __future__ import annotations

from collections import defaultdict
from typing import Any


PITCH_LENGTH = 120
PITCH_WIDTH = 80
XT_BINS_X = 12
XT_BINS_Y = 8


def _identifier(value: Any) -> int | None:
    if isinstance(value, dict):
        value = value.get("id")
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _event_type(event: dict[str, Any]) -> str:
    return str((event.get("type") or {}).get("name") or "")


def attacking_directions(events: list[dict[str, Any]]) -> dict[tuple[int, int], int]:
    shots: dict[tuple[int, int], list[float]] = defaultdict(list)
    goalkeeper_locations: dict[tuple[int, int], list[float]] = defaultdict(list)
    teams: set[int] = set()
    periods: set[int] = set()

    for event in events:
        team_id = _identifier(event.get("team"))
        period = int(event.get("period") or 0)
        location = event.get("location")
        if team_id is None or not isinstance(location, list) or not location:
            continue
        teams.add(team_id)
        periods.add(period)
        if _event_type(event) == "Shot":
            shots[(team_id, period)].append(float(location[0]))
        elif _event_type(event) == "Goalkeeper":
            goalkeeper_locations[(team_id, period)].append(float(location[0]))

    directions: dict[tuple[int, int], int] = {}
    for team_id in teams:
        for period in periods:
            key = (team_id, period)
            cue = shots.get(key) or goalkeeper_locations.get(key)
            if cue:
                mean_x = sum(cue) / len(cue)
                is_goalkeeper_cue = not shots.get(key)
                direction = 1 if mean_x >= 60 else -1
                directions[key] = -direction if is_goalkeeper_cue else direction
            else:
                directions[key] = 1
    return directions


def normalize_location(
    location: list[float] | tuple[float, ...], direction: int
) -> tuple[float, float]:
    x, y = float(location[0]), float(location[1])
    return (x if direction >= 0 else PITCH_LENGTH - x), y


def location_cell(
    location: list[float] | tuple[float, ...],
    direction: int,
    bins_x: int = XT_BINS_X,
    bins_y: int = XT_BINS_Y,
) -> tuple[int, int]:
    x, y = normalize_location(location, direction)
    x_cell = min(bins_x - 1, max(0, int(x / PITCH_LENGTH * bins_x)))
    y_cell = min(bins_y - 1, max(0, int(y / PITCH_WIDTH * bins_y)))
    return x_cell, y_cell
