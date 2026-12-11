"""Grade saved shots-on-goal lines against final shot counts and write the results scorecard.

Each line is scored with the last snapshot taken before the game started and a projection built only from
games before that date. Finished player-games are cached so each run only looks up new ones.
"""
import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.api.nhl_client import NHLClient  # noqa: E402
from src.utils.name_match import team_lookup  # noqa: E402
from src.utils.prop_odds import ODDS_PATH  # noqa: E402
from src.utils.season import to_eastern  # noqa: E402
from src.utils.shots_backtest import load_game_rows, previous_season_id  # noqa: E402
from src.utils.shots_edges import build_edges, read_snapshot_rows  # noqa: E402
from src.utils.shots_projector import build_context, candidates_by_team, project_event_players  # noqa: E402
from src.utils.shots_scorecard import _ts, build_scorecard, close_lines, grade_edges, pick_lines  # noqa: E402

CACHE_PATH = Path('data_files/props/shots_results.json')
SCORECARD_PATH = Path('data_files/props/shots_scorecard.json')
FINISHED_AFTER = timedelta(hours=5)
GIVE_UP_AFTER = timedelta(days=3)
ENTRY_KEYS = ('event_id', 'player', 'home_team', 'away_team', 'commence_time')


def cache_key(event_id, player) -> str:
    return '{}|{}'.format(event_id, player)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--limit', type=int, default=400, help='most new player-games to look up in one run')
    args = parser.parse_args(argv)

    rows = read_snapshot_rows(ODDS_PATH)
    now = datetime.now(timezone.utc)
    lines = [
        l for l in pick_lines(rows)
        if float(l['line']) != int(float(l['line'])) and (_ts(l['commence_time']) + FINISHED_AFTER) < now
    ]
    cache = json.loads(CACHE_PATH.read_text()) if CACHE_PATH.exists() else {}
    pending = sorted({
        (l['event_id'], l['player'], l['home_team'], l['away_team'], l['commence_time'])
        for l in lines if cache_key(l['event_id'], l['player']) not in cache
    })[:args.limit]
    print('finished lines: {} | player-games to look up: {}'.format(len(lines), len(pending)))

    if pending:
        client = NHLClient()
        season = client.display_season()
        context = build_context(client, season, previous_season_id(season))
        by_team = candidates_by_team(client.get_skater_stats(limit=-1, sort='shots'))
        projections = project_event_players(
            client, context, by_team, team_lookup(client.TEAM_NAMES), [dict(zip(ENTRY_KEYS, e)) for e in pending],
        )
        for entry in pending:
            event_id, player, commence = entry[0], entry[1], entry[4]
            proj = projections.get((event_id, player)) or {}
            record = {'event_id': event_id, 'player': player}
            if proj.get('mu') is None:
                if proj.get('reason') != 'no data':
                    cache[cache_key(event_id, player)] = dict(record, status='unprojected', reason=proj.get('reason'))
                continue
            candidates = by_team.get(proj['team'], [])
            player_id = next((c['player_id'] for c in candidates if c['name'] == proj['matched_name']), None)
            start = to_eastern(commence)
            if player_id is None or start is None:
                continue
            game_date = start.date().isoformat()
            try:
                game_rows = load_game_rows(client, player_id, season, timedelta(hours=1))
            except ConnectionError:
                continue
            actual = next((r['shots'] for r in game_rows if r['date'] == game_date), None)
            if actual is None:
                if now - _ts(commence) > GIVE_UP_AFTER:
                    cache[cache_key(event_id, player)] = dict(record, status='no_game_row')
                continue
            cache[cache_key(event_id, player)] = dict(
                record, status='final', actual=actual, mu=proj['mu'], games=proj.get('games'),
                days_since_last=proj.get('days_since_last'), team=proj.get('team'), position=proj.get('position'),
            )
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        CACHE_PATH.write_text(json.dumps(cache, sort_keys=True))

    final = [v for v in cache.values() if v.get('status') == 'final']
    projections = {(v['event_id'], v['player']): {
        'mu': v['mu'], 'games': v.get('games'), 'days_since_last': v.get('days_since_last'),
        'team': v.get('team'), 'position': v.get('position'),
    } for v in final}
    actuals = {(v['event_id'], v['player']): v['actual'] for v in final}
    edges = build_edges(lines, projections)
    graded = grade_edges(edges, actuals, close_lines(rows))
    card = build_scorecard(graded, now.strftime('%Y-%m-%dT%H:%M:%SZ'))
    SCORECARD_PATH.parent.mkdir(parents=True, exist_ok=True)
    SCORECARD_PATH.write_text(json.dumps(card, indent=1))
    print('lines scored: {} | bets: {}'.format(card['lines_scored'], card['segments'][0]['bets']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
