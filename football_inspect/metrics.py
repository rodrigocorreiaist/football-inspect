"""Transparent rollups and screening filters."""

from __future__ import annotations

import pandas as pd


def broad_role(position: str) -> str:
    label = position.casefold()
    if "goalkeeper" in label:
        return "Goalkeeper"
    if any(word in label for word in ("back", "defender", "sweeper")):
        return "Defender"
    if any(word in label for word in ("midfield", "wing", "wide")):
        return "Midfielder"
    if any(word in label for word in ("forward", "striker")):
        return "Forward"
    return "Unclassified"


def summarize_players(player_matches: pd.DataFrame) -> pd.DataFrame:
    """Aggregate match rows and calculate per-90 and context indicators."""
    if player_matches.empty:
        return pd.DataFrame()
    summary = (
        player_matches.groupby("player_id", as_index=False)
        .agg(
            player_name=("player_name", "first"),
            team=("team", "first"),
            position=("position", "first"),
            minutes=("minutes", "sum"),
            appearances=("appeared", "sum"),
            progressive_passes=("progressive_passes", "sum"),
            progressive_carries=("progressive_carries", "sum"),
            pressured_passes=("pressured_passes", "sum"),
            pressured_passes_completed=("pressured_passes_completed", "sum"),
            xt_added=("xt_added", "sum"),
            possession_chains=("possession_chains", "sum"),
            possession_chains_to_shot=("possession_chains_to_shot", "sum"),
            team_pressures_attacking_third_pct=("team_pressures_attacking_third_pct", "mean"),
        )
    )
    summary["role"] = summary["position"].map(broad_role)
    safe_minutes = summary["minutes"].where(summary["minutes"] > 0)
    summary["progressive_passes_per90"] = summary["progressive_passes"] / safe_minutes * 90
    summary["progressive_carries_per90"] = summary["progressive_carries"] / safe_minutes * 90
    summary["progressive_actions_per90"] = (
        summary["progressive_passes"] + summary["progressive_carries"]
    ) / safe_minutes * 90
    summary["xt_added_per90"] = summary["xt_added"] / safe_minutes * 90
    pressured_attempts = summary["pressured_passes"].where(summary["pressured_passes"] > 0)
    summary["pressured_pass_completion_pct"] = (
        summary["pressured_passes_completed"] / pressured_attempts * 100
    )
    chain_attempts = summary["possession_chains"].where(summary["possession_chains"] > 0)
    summary["possession_chains_to_shot_pct"] = (
        summary["possession_chains_to_shot"] / chain_attempts * 100
    )
    return summary


def shortlist_players(
    summary: pd.DataFrame,
    minimum_minutes: float,
    minimum_pressured_passes: int,
    role: str = "All",
) -> pd.DataFrame:
    """Apply explicit sample-size filters and rank by progressive actions/90."""
    eligible = summary[
        (summary["minutes"] >= minimum_minutes)
        & (summary["pressured_passes"] >= minimum_pressured_passes)
    ]
    if role != "All":
        eligible = eligible[eligible["role"] == role]
    return eligible.sort_values(
        ["progressive_actions_per90", "minutes"],
        ascending=[False, False],
        na_position="last",
    ).reset_index(drop=True)
