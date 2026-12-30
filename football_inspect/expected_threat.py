"""A small, sample-fitted expected-threat model for passes and carries."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

import numpy as np

from football_inspect.pitch import XT_BINS_X, XT_BINS_Y, attacking_directions, location_cell


@dataclass(frozen=True)
class ExpectedThreatModel:
    values: np.ndarray
    training_shots: int
    training_moves: int


def fit_expected_threat(
    event_sets: Iterable[list[dict[str, Any]]],
) -> ExpectedThreatModel:
    """Fit an xT grid from shots and completed passes/carries in the loaded sample."""
    shape = (XT_BINS_X, XT_BINS_Y)
    shot_counts = np.zeros(shape, dtype=float)
    shot_xg_sums = np.zeros(shape, dtype=float)
    move_counts = np.zeros(shape, dtype=float)
    transition_counts = np.zeros((*shape, *shape), dtype=float)
    training_shots = 0
    training_moves = 0

    for events in event_sets:
        directions = attacking_directions(events)
        for event in events:
            team_id = (event.get("team") or {}).get("id")
            if (
                team_id is None
                or not isinstance(event.get("location"), list)
                or len(event["location"]) < 2
            ):
                continue
            period = int(event.get("period") or 0)
            direction = directions.get((int(team_id), period), 1)
            start = location_cell(event["location"], direction)
            event_type = (event.get("type") or {}).get("name")
            if event_type == "Shot":
                shot = event.get("shot") or {}
                xg = shot.get("statsbomb_xg")
                if xg is None:
                    xg = int((shot.get("outcome") or {}).get("name") == "Goal")
                shot_counts[start] += 1
                shot_xg_sums[start] += min(1.0, max(0.0, float(xg)))
                training_shots += 1
                continue

            if event_type == "Pass":
                action = event.get("pass") or {}
                end_location = action.get("end_location")
                completed = action.get("outcome") is None
            elif event_type == "Carry":
                action = event.get("carry") or {}
                end_location = action.get("end_location")
                completed = True
            else:
                continue
            if not completed or not isinstance(end_location, list) or len(end_location) < 2:
                continue

            end = location_cell(end_location, direction)
            move_counts[start] += 1
            transition_counts[start[0], start[1], end[0], end[1]] += 1
            training_moves += 1

    global_shot_rate = training_shots / max(1, training_shots + training_moves)
    all_xg = float(shot_xg_sums.sum() / training_shots) if training_shots else 0.0
    shot_prior = 5.0
    move_prior = 4.0
    shot_probabilities = (shot_counts + shot_prior * global_shot_rate) / (
        shot_counts + move_counts + shot_prior
    )
    goal_probabilities = (shot_xg_sums + 6.0 * all_xg) / (shot_counts + 6.0)

    transition_probabilities = np.zeros((*shape, *shape), dtype=float)
    for x in range(XT_BINS_X):
        for y in range(XT_BINS_Y):
            # Smooth sparse zones toward short forward moves, rather than a
            # flat global transition prior that erases the pitch gradient.
            prior = np.zeros(shape, dtype=float)
            for dx, dy, weight in ((1, 0, 3.0), (1, -1, 1.0), (1, 1, 1.0), (2, 0, 1.0)):
                next_x, next_y = x + dx, y + dy
                if next_x < XT_BINS_X and 0 <= next_y < XT_BINS_Y:
                    prior[next_x, next_y] += weight
            prior_total = float(prior.sum())
            if prior_total:
                prior /= prior_total
            observed = transition_counts[x, y]
            denominator = float(move_counts[x, y]) + move_prior
            transition_probabilities[x, y] = (
                observed + move_prior * prior
            ) / denominator

    values = np.zeros(shape, dtype=float)
    for _ in range(500):
        continuation = np.sum(transition_probabilities * values, axis=(2, 3))
        updated = (
            shot_probabilities * goal_probabilities
            + (1.0 - shot_probabilities) * continuation
        )
        if float(np.max(np.abs(updated - values))) < 1e-10:
            values = updated
            break
        values = updated
    return ExpectedThreatModel(values, training_shots, training_moves)


def added_threat(
    model: ExpectedThreatModel,
    start: list[float],
    end: list[float],
    direction: int,
) -> float:
    start_cell = location_cell(start, direction)
    end_cell = location_cell(end, direction)
    return float(model.values[end_cell] - model.values[start_cell])
