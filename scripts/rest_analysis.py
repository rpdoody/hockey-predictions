'''Check whether back-to-backs and rest gaps explain where the model misses. Analysis only.

Uses no network unless --backfill-rest is given. The pick log is never changed.
'''
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.api.nhl_client import NHLClient  # noqa: E402
from src.utils.odds_storage import get_game_odds_history  # noqa: E402
from src.utils.pick_log import read_pick_log  # noqa: E402
from src.utils.rest_analysis import (  # noqa: E402
    GAPS, SITUATIONS, fill_missing_rest, format_table, group_entries, rest_gap, rest_situation, summarize,
)
from src.utils.rest_days import team_game_dates  # noqa: E402
from src.utils.scoring import build_entries, select_records  # noqa: E402

LOG_DIR = ROOT / 'data_files' / 'pick_log'
SCORES_PATH = ROOT / 'data_files' / 'results' / 'final_scores.json'


def has_rest(record: dict) -> bool:
    return record.get('home_rest_days') is not None and record.get('away_rest_days') is not None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--which', choices=['first', 'last'], default='last')
    parser.add_argument('--min-edge', type=float, default=0.03)
    parser.add_argument('--backfill-rest', action='store_true',
                        help='compute rest for games logged without it, from team schedules (fetches them)')
    args = parser.parse_args(argv)

    os.chdir(ROOT)
    rows = read_pick_log(LOG_DIR)
    if not rows or not SCORES_PATH.exists():
        print('Need a pick log and data_files/results/final_scores.json; run scripts/score_picks.py first.')
        return 1
    results = json.loads(SCORES_PATH.read_text())
    records = select_records(rows, args.which)
    logged_with_rest = sum(1 for r in records if has_rest(r))
    backfilled = 0
    if args.backfill_rest:
        client, cache = NHLClient(), {}
        records, backfilled = fill_missing_rest(
            records, lambda team, season: team_game_dates(client, team, season, cache))
    entries, pending = build_entries(records, results, get_game_odds_history, args.min_edge)
    by_game = {r.get('espn_game_id'): r for r in records}

    print('Scored games: {} ({} waiting on results).'.format(len(entries), pending))
    print('Rest data for {} of {} games: {} logged, {} backfilled.'.format(
        sum(1 for r in records if has_rest(r)), len(records), logged_with_rest, backfilled))
    print('miss = home result minus predicted home win probability; z = model miss / its expected noise (|z| > 2 is worth a look).')
    for title, label, order in (
        ('Back-to-back status', rest_situation, SITUATIONS),
        ('Rest gap (days since last game, capped at 4)', rest_gap, GAPS),
    ):
        print('\n'.join(format_table(title, group_entries(entries, by_game, label), order)))
    overall = summarize(entries)
    if overall['n']:
        print('\nAll games: model brier {:.4f}, market brier {:.4f}'.format(overall['model_brier'], overall['market_brier']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
