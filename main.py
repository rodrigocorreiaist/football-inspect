from __future__ import annotations

from pathlib import Path

import plotly.express as px
import streamlit as st

from football_inspect.data import available_competitions, load_player_match_data
from football_inspect.metrics import shortlist_players, summarize_players
from football_inspect.visualization import pitch_figure


st.set_page_config(page_title="football-inspect", page_icon="⚽", layout="wide")
st.title("football-inspect")
st.caption("Player screening from StatsBomb Open Data · shortlist for video review, not automatic decisions")

with st.sidebar:
    st.header("Data and filters")
    data_dir = st.text_input("StatsBomb Open Data folder", value="data/open-data")

root = Path(data_dir).expanduser()
if not root.exists():
    st.info("No local dataset found. Follow the README quick start to download a small StatsBomb sample.")
    st.stop()

try:
    competition_seasons = available_competitions(root)
except (OSError, ValueError) as error:
    st.error(f"Could not read the local match metadata: {error}")
    st.stop()

if not competition_seasons:
    st.warning("No match files found. Expected matches/<competition_id>/<season_id>.json.")
    st.stop()

with st.sidebar:
    selected = st.selectbox(
        "Competition and season",
        competition_seasons,
        format_func=lambda item: f"{item['competition_name']} · {item['season_name']}",
    )

try:
    player_matches, match_count, expected_threat = load_player_match_data(
        root, selected["competition_id"], selected["season_id"]
    )
except (OSError, ValueError) as error:
    st.error(f"Could not load this competition-season: {error}")
    st.stop()

summary = summarize_players(player_matches)
max_minutes = int(summary["minutes"].max()) if not summary.empty else 0
with st.sidebar:
    minimum_minutes = st.number_input(
        "Minimum minutes",
        min_value=0,
        max_value=max_minutes,
        value=min(450, max_minutes),
        step=90,
    )
    minimum_pressured_passes = st.number_input(
        "Minimum pressured passes",
        min_value=0,
        max_value=int(summary["pressured_passes"].max()) if not summary.empty else 0,
        value=min(10, int(summary["pressured_passes"].max())) if not summary.empty else 0,
        step=5,
    )
    role_options = ["All", *sorted(set(summary["role"]) - {"Unclassified"})]
    selected_role = st.selectbox("Role", role_options)

shortlist = shortlist_players(
    summary, minimum_minutes, minimum_pressured_passes, selected_role
)
player_by_id = shortlist.set_index("player_id")
st.caption(
    f"{selected['competition_name']} · {selected['season_name']} · "
    f"{match_count} matches in this local dataset. A limited download is not a full-season ranking."
)
metric_columns = st.columns(3)
metric_columns[0].metric("Players in dataset", f"{len(summary):,}")
metric_columns[1].metric("Players meeting filters", f"{len(shortlist):,}")
metric_columns[2].metric("Matches loaded", f"{match_count:,}")

st.subheader("Shortlist")
st.write(
    "Filtered by minimum minutes and pressured-pass sample size, then ranked by "
    "progressive actions per 90. No composite score is used."
)
columns = [
    "player_name",
    "team",
    "role",
    "minutes",
    "appearances",
    "progressive_passes_per90",
    "progressive_carries_per90",
    "progressive_actions_per90",
    "xt_added_per90",
    "pressured_passes",
    "pressured_pass_completion_pct",
    "possession_chains",
    "possession_chains_to_shot_pct",
    "team_pressures_attacking_third_pct",
]
st.dataframe(
    shortlist[columns].head(25),
    use_container_width=True,
    hide_index=True,
    column_config={
        "player_name": "Player",
        "team": "Team",
        "role": "Role",
        "minutes": st.column_config.NumberColumn("Minutes", format="%.0f"),
        "appearances": "Apps",
        "progressive_passes_per90": st.column_config.NumberColumn("Prog. passes/90", format="%.2f"),
        "progressive_carries_per90": st.column_config.NumberColumn("Prog. carries/90", format="%.2f"),
        "progressive_actions_per90": st.column_config.NumberColumn("Prog. actions/90", format="%.2f"),
        "xt_added_per90": st.column_config.NumberColumn("xT added/90", format="%.3f"),
        "pressured_passes": "Pressured pass attempts",
        "pressured_pass_completion_pct": st.column_config.NumberColumn("Pressured pass completion", format="%.1f%%"),
        "possession_chains": "Chains involved",
        "possession_chains_to_shot_pct": st.column_config.NumberColumn("Involved chains to shot", format="%.1f%%"),
        "team_pressures_attacking_third_pct": st.column_config.NumberColumn(
            "Team high-zone pressure share", format="%.1f%%"
        ),
    },
)

st.subheader("2D pitch map and expected threat")
if shortlist.empty:
    st.info("A player must meet the current shortlist filters to appear on the pitch map.")
else:
    map_player_id = st.selectbox(
        "Player to map",
        options=shortlist["player_id"].tolist(),
        format_func=lambda player_id: (
            f"{player_by_id.loc[player_id, 'player_name']} · "
            f"{player_by_id.loc[player_id, 'team']}"
        ),
    )
    player_rows = player_matches[player_matches["player_id"] == map_player_id]
    player_actions = [
        action
        for action_list in player_rows["actions"]
        for action in action_list
    ]
    st.plotly_chart(
        pitch_figure(
            expected_threat,
            player_actions,
            str(player_by_id.loc[map_player_id, "player_name"]),
        ),
        use_container_width=True,
    )
    st.caption(
        f"xT fitted in-sample on the selected dataset: {expected_threat.training_shots} shots "
        f"and {expected_threat.training_moves} completed passes/carries. "
        "The field is normalized so the player attacks toward the right."
    )

st.subheader("Compare players")
if shortlist.empty:
    st.info("No players meet these filters. Lower the minimums or load more matches.")
else:
    selected_ids = st.multiselect(
        "Choose up to five shortlisted players",
        options=shortlist["player_id"].tolist(),
        format_func=lambda player_id: (
            f"{player_by_id.loc[player_id, 'player_name']} · "
            f"{player_by_id.loc[player_id, 'team']}"
        ),
        max_selections=5,
    )
    if selected_ids:
        compared = player_by_id.loc[selected_ids].reset_index()
        chart = px.scatter(
            compared,
            x="progressive_actions_per90",
            y="pressured_pass_completion_pct",
            size="minutes",
            hover_name="player_name",
            color="role",
            labels={
                "progressive_actions_per90": "Progressive actions per 90",
                "pressured_pass_completion_pct": "Pressured-pass completion (%)",
                "role": "Broad role",
                "minutes": "Minutes",
            },
            title="Progression and pressured-pass completion",
        )
        st.plotly_chart(chart, use_container_width=True)
        st.dataframe(
            compared[columns],
            use_container_width=True,
            hide_index=True,
        )

with st.expander("How to interpret this view"):
    st.markdown(
        """
        - Progressive passes count only completed passes; carries use a simple forward-distance threshold.
        - Attack direction is inferred from shots or goalkeeper locations by team and half. If neither exists, the calculation falls back to increasing x.
        - Pressured-pass completion is descriptive, not a stand-alone measure of press resistance. Always inspect the attempts column.
        - xT is a compact model fitted on the selected matches, not a league-wide reference model; xT added is the change in estimated threat from a completed pass/carry.
        - “Chains involved” counts distinct team possessions with a pass, carry, dribble or shot by the player; “to shot” is the share of those chains containing a team shot.
        - High-zone pressure share is a team-level proxy: the share of that team's recorded Pressure events in the attacking third during the player's appearances. It is not a measure of block height or an individual pressing score.
        - Position, team tactics, opponents, score state, sample size and competition context are not adjusted for.
        - Use the shortlist to prioritize video review. It is not an automatic signing recommendation.
        """
    )
