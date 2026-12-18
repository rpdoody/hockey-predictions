"""Team stats from the NHL web standings feed, for when the stats REST host rejects requests.

The model needs only games played and goals for and against per game, and the standings
feed (api-web.nhle.com) carries those. It covers the current season only.
"""
from typing import Callable, Optional

STANDINGS_URL = "https://api-web.nhle.com/v1/standings/now"


def standings_rows(standings: dict, season: str, team_ids: dict) -> list:
    """Rows shaped like the stats host's team/summary rows, for one season."""
    rows = []
    for team in standings.get("standings", []):
        if str(team.get("seasonId")) != str(season):
            continue
        abbrev = (team.get("teamAbbrev") or {}).get("default")
        team_id = team_ids.get(abbrev)
        if not team_id:
            continue
        games = team.get("gamesPlayed") or 0
        goals_for = team.get("goalFor") or 0
        goals_against = team.get("goalAgainst") or 0
        rows.append({
            "teamId": team_id,
            "teamFullName": (team.get("teamName") or {}).get("default", ""),
            "gamesPlayed": games,
            "wins": team.get("wins", 0),
            "losses": team.get("losses", 0),
            "otLosses": team.get("otLosses", 0),
            "points": team.get("points", 0),
            "goalsFor": goals_for,
            "goalsAgainst": goals_against,
            "goalsForPerGame": goals_for / games if games else 0,
            "goalsAgainstPerGame": goals_against / games if games else 0,
        })
    return rows


def install_team_stats_fallback(
    client, season_id: str, fetch_standings: Optional[Callable[[], dict]] = None,
) -> None:
    """Wrap client.get_team_stats so a stats-host failure falls back to the standings feed."""
    original = client.get_team_stats
    fetch = fetch_standings or (lambda: client._fetch_sync(STANDINGS_URL))
    results: dict = {}

    def get_team_stats(season=None):
        wanted = str(season or season_id)
        if wanted in results:
            return results[wanted]
        try:
            data = original(season)
            if data.get("data"):
                results[wanted] = data
                return data
            reason = "stats host returned no rows"
        except Exception as exc:
            reason = str(exc)
        if wanted != str(season_id):
            print(f"[team_stats] {wanted}: {reason}; no standings fallback for other seasons")
            results[wanted] = {"data": []}
            return results[wanted]
        try:
            rows = standings_rows(fetch(), wanted, client.TEAM_ID_MAP)
        except Exception as exc:
            print(f"[team_stats] {wanted}: {reason}; standings fallback failed: {exc}")
            rows = []
        else:
            print(f"[team_stats] {wanted}: {reason}; using {len(rows)} teams from the standings feed")
        results[wanted] = {"data": rows}
        return results[wanted]

    client.get_team_stats = get_team_stats
