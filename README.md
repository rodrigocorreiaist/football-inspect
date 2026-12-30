# football-inspect

**A small, explainable football recruitment-screening project.** This portfolio MVP uses event-level data from [StatsBomb Open Data](https://github.com/statsbomb/open-data) to make a player shortlist for follow-up video review. It is an introductory example of Python, pandas, Streamlit and Plotly—not a signing recommendation or a finished scouting model.

## What it does

- Reads the standard StatsBomb Open Data folder structure from your computer.
- Summarizes player minutes, progressive actions, xT added, pressured-pass completion and possession-chain outcomes.
- Shows a team's high-zone pressure share as a contextual proxy, not an individual pressing score.
- Maps a player's progressive passes/carries, pressures and shots on a 2D pitch over the fitted xT surface.
- Filters a shortlist by playing time and pressure sample size, then compares selected players.
- Downloads a competition and season locally, optionally limiting the number of matches for a quick first run.

The shortlist is ranked by **progressive actions per 90** after the selected minimum-minutes and minimum-pressured-passes filters. It does not combine the indicators into an opaque score.

SQLite is intentionally omitted: this single-user MVP can read the selected local JSON files directly and use pandas for rollups, so a database would add setup without improving the workflow.

## Quick start

Use Python 3.10 or newer. From the repository root:

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
```

Fetch a small sample of La Liga 2015/16 (competition ID `11`, season ID `27`):

```bash
python -m football_inspect.fetch_data --competition 11 --season 27 --limit 20
```

The downloader gets the competition/match metadata and the event and lineup JSON for the selected matches from StatsBomb's public Open Data repository. Omit `--limit 20` to fetch every match in that competition-season. A partial sample is useful for trying the app, but it is not season-wide evidence and player rankings can change substantially.

Run the app:

```bash
streamlit run main.py
```

By default, the app looks in `data/open-data`. To use data you obtained yourself, enter the path to its Open Data root in the sidebar. The expected layout is:

```text
open-data/
├── competitions.json
├── matches/<competition_id>/<season_id>.json
├── events/<match_id>.json
└── lineups/<match_id>.json
```

## Indicators and assumptions

| Indicator | MVP definition |
|---|---|
| Minutes | Playing time estimated from the starting XI, substitutions and the last event in each match. |
| Progressive pass | Completed pass whose end location is at least 15 StatsBomb x-coordinate units closer to the opponent's goal than its start. |
| Progressive carry | Carry whose end location advances at least 15 x-coordinate units toward the opponent's goal. |
| Progressive actions per 90 | Completed progressive passes plus progressive carries, divided by minutes and multiplied by 90. |
| xT added per 90 | Change in the sample-fitted expected-threat value between the start and end of completed passes/carries, summed per 90. |
| Pressured-pass completion | Completed passes marked `under_pressure`, divided by all passes marked `under_pressure`. The attempt count is always shown because small samples are noisy. |
| Possession chains to shot | Among distinct team possessions with a player's pass, carry, dribble or shot, the percentage that contain a team shot. Chain count is shown as its sample size. |
| High-zone pressure share | Average share of the player's team's recorded Pressure events in the attacking third during matches the player appeared in. This is a team-level territory proxy, not an individual pressing score or defensive-line height. |
| Role | Broad goalkeeper/defender/midfielder/forward grouping inferred from the lineup position text; missing positions are unclassified. |

### xT model and 2D map

The xT surface is fitted from the selected local matches: completed passes/carries estimate movement between 12 × 8 pitch zones, while shots and their StatsBomb xG estimate zone scoring value. Sparse transition zones use a small forward-neighbor prior. The displayed xT-added values are therefore an in-sample, sample-dependent estimate—not a league-wide reference model—and can be unstable when the downloaded sample is small. The 2D map normalizes each event so the selected player's team attacks toward the right; it layers the xT surface with progressive actions, pressures and shots.

StatsBomb coordinates run from 0 to 120 along the pitch. The app infers each team's attacking direction per half from its shot locations; if a side has no shot in that half, it uses goalkeeper event locations, and if neither gives a cue it falls back to increasing x. That last fallback can misclassify progression, pressure zones and xT, so treat those comparisons cautiously.

## Limitations

- Minutes and event metrics depend on available, correctly matched lineup and event files. Missing files are reported rather than silently treated as zero.
- This is a match-event summary, not a role-adjusted model. Position, team tactics, opponent, score state, competition level and match sample can all affect the numbers.
- Progressive actions use a simple distance threshold and do not account for pass value, pressure intensity, defensive line height, or whether the action was the best available choice.
- Pressured-pass completion is not a general measure of a player's ability to resist pressure; it only describes the passes StatsBomb marks as under pressure.
- The high-zone pressure share describes where a team recorded Pressure events, not its defensive block height or one player's pressing quality.
- Possession-chain-to-shot is a coarse involvement proxy: it does not credit/debit the player's action within the chain or adjust for possession length and team strength.
- xT is fitted from the loaded competition-season sample with light smoothing; it should not be compared across unrelated samples as if it were a fixed external model.
- Use the shortlist to choose players for video review, not to make automatic signing decisions. Verify promising and surprising cases in full-match context.

## Tests

```bash
python -m pytest
```

Tests use small synthetic event and lineup objects; they are not real player or match findings.
