"""Download selected StatsBomb Open Data matches into the ignored data folder."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


BASE_URL = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"


def _download(url: str, destination: Path) -> None:
    request = Request(url, headers={"User-Agent": "football-inspect-portfolio-mvp"})
    try:
        with urlopen(request, timeout=30) as response:
            destination.write_bytes(response.read())
    except (HTTPError, URLError, TimeoutError) as error:
        destination.unlink(missing_ok=True)
        raise RuntimeError(f"Could not download {url}: {error}") from error


def fetch(competition_id: int, season_id: int, limit: int | None, output: Path) -> int:
    output.mkdir(parents=True, exist_ok=True)
    competitions_path = output / "competitions.json"
    _download(f"{BASE_URL}/competitions.json", competitions_path)

    matches_relative = f"matches/{competition_id}/{season_id}.json"
    matches_path = output / matches_relative
    matches_path.parent.mkdir(parents=True, exist_ok=True)
    _download(f"{BASE_URL}/{matches_relative}", matches_path)
    matches = json.loads(matches_path.read_text(encoding="utf-8"))
    if limit is not None:
        matches = matches[:limit]
        matches_path.write_text(json.dumps(matches, ensure_ascii=False, indent=2), encoding="utf-8")

    for index, match in enumerate(matches, start=1):
        match_id = int(match["match_id"])
        for kind in ("events", "lineups"):
            relative = f"{kind}/{match_id}.json"
            destination = output / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            _download(f"{BASE_URL}/{relative}", destination)
        print(f"Downloaded match {index}/{len(matches)} (ID {match_id})")
    return len(matches)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--competition", type=int, required=True, help="StatsBomb competition ID")
    parser.add_argument("--season", type=int, required=True, help="StatsBomb season ID")
    parser.add_argument("--limit", type=int, help="Optional maximum number of matches to download")
    parser.add_argument("--output", type=Path, default=Path("data/open-data"), help="Local Open Data directory")
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be a positive integer")
    try:
        count = fetch(args.competition, args.season, args.limit, args.output)
    except (KeyError, ValueError, RuntimeError) as error:
        parser.error(str(error))
    print(f"Downloaded {count} matches to {args.output}")


if __name__ == "__main__":
    main()
