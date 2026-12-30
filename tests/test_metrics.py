import json

import pandas as pd

from football_inspect.data import available_competitions, load_player_match_data, process_match
from football_inspect.metrics import shortlist_players, summarize_players


def _match():
    return {
        "match_id": 101,
        "match_date": "2020-01-01",
        "competition": {"competition_id": 11, "competition_name": "Test League"},
        "season": {"season_id": 27, "season_name": "Test Season"},
    }


def _lineups():
    return [
        {
            "team_id": 1,
            "team_name": "Home",
            "lineup": [
                {
                    "player_id": 10,
                    "player_name": "Starter",
                    "positions": [
                        {
                            "position": "Central Midfield",
                            "from": "00:00:00.000",
                            "start_reason": "Starting XI",
                        }
                    ],
                },
                {
                    "player_id": 11,
                    "player_name": "Substitute",
                    "positions": [{"position": "Central Midfield", "from": "60:00.000"}],
                },
                {
                    "player_id": 12,
                    "player_name": "Unused substitute",
                    "positions": [{"position": "Central Midfield", "from": "60:00.000"}],
                },
            ],
        }
    ]


def _events():
    return [
        {"type": {"name": "Half Start"}, "team": {"id": 1}, "minute": 0, "second": 0, "period": 1},
        {
            "type": {"name": "Shot"},
            "team": {"id": 1},
            "possession": 1,
            "possession_team": {"id": 1},
            "location": [100, 40],
            "minute": 30,
            "second": 0,
            "period": 1,
        },
        {
            "type": {"name": "Pass"},
            "team": {"id": 1, "name": "Home"},
            "possession": 1,
            "possession_team": {"id": 1},
            "player": {"id": 10, "name": "Starter"},
            "location": [50, 30],
            "pass": {"end_location": [70, 30]},
            "under_pressure": True,
            "minute": 40,
            "second": 0,
            "period": 1,
        },
        {
            "type": {"name": "Pass"},
            "team": {"id": 1, "name": "Home"},
            "possession": 1,
            "possession_team": {"id": 1},
            "player": {"id": 10, "name": "Starter"},
            "location": [60, 30],
            "pass": {"end_location": [90, 30], "outcome": {"name": "Incomplete"}},
            "under_pressure": True,
            "minute": 50,
            "second": 0,
            "period": 1,
        },
        {
            "type": {"name": "Substitution"},
            "team": {"id": 1, "name": "Home"},
            "player": {"id": 10, "name": "Starter"},
            "substitution": {"replacement": {"id": 11, "name": "Substitute"}},
            "minute": 60,
            "second": 0,
            "period": 1,
        },
        {
            "type": {"name": "Carry"},
            "team": {"id": 1, "name": "Home"},
            "possession": 1,
            "possession_team": {"id": 1},
            "player": {"id": 11, "name": "Substitute"},
            "location": [70, 35],
            "carry": {"end_location": [90, 35]},
            "minute": 70,
            "second": 0,
            "period": 1,
        },
        {
            "type": {"name": "Pressure"},
            "team": {"id": 1, "name": "Home"},
            "player": {"id": 10, "name": "Starter"},
            "location": [100, 25],
            "minute": 72,
            "second": 0,
            "period": 1,
        },
        {
            "type": {"name": "Pressure"},
            "team": {"id": 1, "name": "Home"},
            "player": {"id": 10, "name": "Starter"},
            "location": [30, 55],
            "minute": 73,
            "second": 0,
            "period": 1,
        },
        {"type": {"name": "Half End"}, "team": {"id": 1}, "minute": 90, "second": 0, "period": 1},
    ]


def test_process_match_counts_completed_progression_pressure_and_sub_minutes():
    rows = process_match(_match(), _events(), _lineups())
    by_id = {row["player_id"]: row for row in rows}

    assert by_id[10]["minutes"] == 60
    assert by_id[10]["progressive_passes"] == 1
    assert by_id[10]["pressured_passes"] == 2
    assert by_id[10]["pressured_passes_completed"] == 1
    assert by_id[11]["minutes"] == 30
    assert by_id[11]["progressive_carries"] == 1
    assert by_id[10]["possession_chains_to_shot"] == 1
    assert by_id[11]["possession_chains_to_shot"] == 1
    assert by_id[10]["team_pressures_attacking_third_pct"] == 50


def test_progression_uses_inferred_attacking_direction():
    events = _events()
    events.append(
        {
            "type": {"name": "Shot"},
            "team": {"id": 1},
            "possession": 1,
            "possession_team": {"id": 1},
            "location": [20, 40],
            "minute": 80,
            "second": 0,
            "period": 2,
        }
    )
    events.append(
        {
            "type": {"name": "Carry"},
            "team": {"id": 1, "name": "Home"},
            "player": {"id": 11, "name": "Substitute"},
            "location": [70, 35],
            "carry": {"end_location": [40, 35]},
            "minute": 85,
            "second": 0,
            "period": 2,
        }
    )
    by_id = {row["player_id"]: row for row in process_match(_match(), events, _lineups())}
    assert by_id[11]["progressive_carries"] == 2


def test_summary_and_shortlist_handle_zero_minutes_and_sample_cutoffs():
    rows = process_match(_match(), _events(), _lineups())
    summary = summarize_players(pd.DataFrame(rows))
    unused = summary.set_index("player_id").loc[12]
    substitute = summary.set_index("player_id").loc[11]
    starter = summary.set_index("player_id").loc[10]
    assert unused["appearances"] == 0
    assert substitute["appearances"] == 1
    assert starter["appearances"] == 1
    assert unused["progressive_actions_per90"] != unused["progressive_actions_per90"]
    assert unused["pressured_pass_completion_pct"] != unused["pressured_pass_completion_pct"]
    shortlisted = shortlist_players(summary, minimum_minutes=45, minimum_pressured_passes=2)
    assert shortlisted["player_id"].tolist() == [10]


def test_loader_reads_statsbomb_competition_and_lineup_fields(tmp_path):
    root = tmp_path / "open-data"
    (root / "matches" / "11").mkdir(parents=True)
    (root / "events").mkdir()
    (root / "lineups").mkdir()
    (root / "matches" / "11" / "27.json").write_text(json.dumps([_match()]), encoding="utf-8")
    (root / "events" / "101.json").write_text(json.dumps(_events()), encoding="utf-8")
    (root / "lineups" / "101.json").write_text(json.dumps(_lineups()), encoding="utf-8")

    choices = available_competitions(root)
    player_matches, count, expected_threat = load_player_match_data(root, 11, 27)

    assert choices[0]["competition_name"] == "Test League"
    assert choices[0]["season_name"] == "Test Season"
    assert count == 1
    assert player_matches.iloc[0]["team"] == "Home"
    assert expected_threat.training_shots == 1
    assert expected_threat.training_moves == 2
    assert expected_threat.values.shape == (12, 8)
