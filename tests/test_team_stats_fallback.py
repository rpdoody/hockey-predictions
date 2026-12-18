"""The standings fallback must give the model the same fields the stats host does."""
from src.api.nhl_client import NHLClient
from src.api.team_stats_fallback import install_team_stats_fallback, standings_rows

STANDINGS = {
    "standings": [
        {
            "seasonId": 20262027, "gamesPlayed": 20, "goalFor": 70, "goalAgainst": 50,
            "wins": 12, "losses": 6, "otLosses": 2, "points": 26,
            "teamAbbrev": {"default": "TOR"}, "teamName": {"default": "Toronto Maple Leafs"},
        },
        {
            "seasonId": 20252026, "gamesPlayed": 82, "goalFor": 250, "goalAgainst": 240,
            "teamAbbrev": {"default": "MTL"}, "teamName": {"default": "Montreal Canadiens"},
        },
    ]
}


def _failing(season=None):
    raise ConnectionError("HTTP 400")


def test_rows_only_include_the_requested_season():
    rows = standings_rows(STANDINGS, "20262027", NHLClient.TEAM_ID_MAP)
    assert [row["teamId"] for row in rows] == [NHLClient.TEAM_ID_MAP["TOR"]]
    assert rows[0]["goalsForPerGame"] == 3.5
    assert rows[0]["goalsAgainstPerGame"] == 2.5


def test_team_summary_uses_standings_when_stats_host_fails():
    client = NHLClient()
    client.get_team_stats = _failing
    install_team_stats_fallback(client, "20262027", fetch_standings=lambda: STANDINGS)
    summary = client.get_team_summary("TOR", season="20262027")
    assert summary["team"] == "TOR"
    assert summary["games_played"] == 20
    assert summary["goals_for_pg"] == 3.5
    assert summary["goals_against_pg"] == 2.5


def test_other_seasons_stay_empty_when_stats_host_fails():
    client = NHLClient()
    client.get_team_stats = _failing
    install_team_stats_fallback(client, "20262027", fetch_standings=lambda: STANDINGS)
    assert client.get_team_stats("20252026") == {"data": []}


def test_stats_host_data_is_used_when_it_works():
    client = NHLClient()
    good = {"data": [{"teamId": 10, "gamesPlayed": 5}]}
    client.get_team_stats = lambda season=None: good
    install_team_stats_fallback(client, "20262027", fetch_standings=lambda: STANDINGS)
    assert client.get_team_stats("20262027") is good
