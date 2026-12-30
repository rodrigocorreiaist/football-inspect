"""Plotly football-pitch views."""

from __future__ import annotations

from typing import Any

import plotly.graph_objects as go

from football_inspect.expected_threat import ExpectedThreatModel
from football_inspect.pitch import PITCH_LENGTH, PITCH_WIDTH, XT_BINS_X, XT_BINS_Y


def pitch_figure(
    model: ExpectedThreatModel,
    actions: list[dict[str, Any]],
    player_name: str,
) -> go.Figure:
    """Draw the fitted xT surface and the selected player's event locations."""
    fig = go.Figure()
    x_centers = [(index + 0.5) * PITCH_LENGTH / XT_BINS_X for index in range(XT_BINS_X)]
    y_centers = [(index + 0.5) * PITCH_WIDTH / XT_BINS_Y for index in range(XT_BINS_Y)]
    fig.add_trace(
        go.Heatmap(
            x=x_centers,
            y=y_centers,
            z=model.values.T,
            colorscale="YlOrRd",
            opacity=0.58,
            colorbar={"title": "xT"},
            hovertemplate="xT: %{z:.3f}<extra></extra>",
            name="Expected threat",
        )
    )

    for action_type, label, color in (
        ("Pass", "Progressive passes", "#1665d8"),
        ("Carry", "Progressive carries", "#00a676"),
    ):
        moves = [
            action
            for action in actions
            if action["type"] == action_type
            and action["progressive"]
            and action["end_x"] is not None
            and action["end_y"] is not None
        ]
        if not moves:
            continue
        x_values: list[float | None] = []
        y_values: list[float | None] = []
        hover_values: list[str | None] = []
        for action in moves:
            x_values.extend([action["x"], action["end_x"], None])
            y_values.extend([action["y"], action["end_y"], None])
            description = (
                f"{label[:-1]} · {action['match_date']} · "
                f"xT added {action['xT_added']:+.3f}"
            )
            hover_values.extend([description, description, None])
        fig.add_trace(
            go.Scatter(
                x=x_values,
                y=y_values,
                mode="lines",
                name=label,
                line={"color": color, "width": 2},
                text=hover_values,
                hovertemplate="%{text}<extra></extra>",
            )
        )

    pressures = [action for action in actions if action["type"] == "Pressure"]
    if pressures:
        fig.add_trace(
            go.Scatter(
                x=[action["x"] for action in pressures],
                y=[action["y"] for action in pressures],
                mode="markers",
                name="Pressures",
                marker={"color": "#df2935", "size": 6, "opacity": 0.68},
                text=[action["match_date"] for action in pressures],
                hovertemplate="Pressure · %{text}<extra></extra>",
            )
        )

    shots = [action for action in actions if action["type"] == "Shot"]
    if shots:
        fig.add_trace(
            go.Scatter(
                x=[action["x"] for action in shots],
                y=[action["y"] for action in shots],
                mode="markers",
                name="Shots",
                marker={
                    "color": ["#5b2c83" if action["is_goal"] else "#f2c14e" for action in shots],
                    "size": 10,
                    "symbol": "star",
                    "line": {"color": "#333333", "width": 0.5},
                },
                text=[action["match_date"] for action in shots],
                hovertemplate="Shot · %{text}<extra></extra>",
            )
        )

    line = {"color": "white", "width": 1.2}
    for x0, x1, y0, y1, shape_type in (
        (0, PITCH_LENGTH, 0, PITCH_WIDTH, "rect"),
        (PITCH_LENGTH / 2, PITCH_LENGTH / 2, 0, PITCH_WIDTH, "line"),
        (0, 18, 20, 60, "rect"),
        (PITCH_LENGTH - 18, PITCH_LENGTH, 20, 60, "rect"),
        (0, 6, 30, 50, "rect"),
        (PITCH_LENGTH - 6, PITCH_LENGTH, 30, 50, "rect"),
        (PITCH_LENGTH / 2 - 10, PITCH_LENGTH / 2 + 10, 30, 50, "circle"),
    ):
        fig.add_shape(
            type=shape_type,
            x0=x0,
            x1=x1,
            y0=y0,
            y1=y1,
            line=line,
            fillcolor="rgba(0,0,0,0)",
            layer="above",
        )
    fig.add_shape(
        type="circle",
        x0=58,
        x1=62,
        y0=38,
        y1=42,
        line=line,
        fillcolor="rgba(0,0,0,0)",
        layer="above",
    )
    fig.update_layout(
        title=f"{player_name} · actions on an attack-normalized pitch",
        height=600,
        margin={"l": 10, "r": 15, "t": 55, "b": 10},
        legend={"orientation": "h", "y": -0.08},
        plot_bgcolor="#26734d",
        paper_bgcolor="rgba(0,0,0,0)",
    )
    fig.update_xaxes(range=[0, PITCH_LENGTH], visible=False, constrain="domain")
    fig.update_yaxes(
        range=[PITCH_WIDTH, 0],
        visible=False,
        scaleanchor="x",
        scaleratio=1,
    )
    return fig
