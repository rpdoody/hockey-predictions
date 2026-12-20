'''Check whether back-to-backs and rest gaps explain where the model misses. Analysis only; no network.'''
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.utils.odds_storage import get_game_odds_history  # noqa: E402
from src.utils.pick_log import read_pick_log  # noqa: E402
from src.utils.rest_analysis import GAPS, SITUATIONS, format_table, group_entries, rest_gap, rest_situation, summarize  # noqa: E402
from src.utils.scoring import build_entries, select_records  # noqa: E402

LOG_DIR = ROOT / 'data_files' / 'pick_log'
SCORES_PATH = ROOT / 'data_files' / 'results' / 'final_scores.json'


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--which', choices=['first', 'last'], default='last')
    parser.add_argument('--min-edge', type=float, default=0.03)
    args = parser.parse_args(argv)

    rows = read_pick_log(LOG_DIR)
    if not rows or not SCORES_PATH.exists():
        print('Need a pick log and data_files/results/final_scores.json; run scripts/score_picks.py first.')
        return 1
    results = json.loads(SCORES_PATH.read_text())
    records = select_records(rows, args.which)
    entries, pending = build_entries(records, results, get_game_odds_history, args.min_edge)
    by_game = {r.get('espn_game_id'): r for r in records}
    with_rest = sum(1 for r in records if r.get('home_rest_days') is not None and r.get('away_rest_days') is not None)

    print('Scored games: {} ({} waiting on results). Logged with rest data: {} of {}.'.format(
        len(entries), pending, with_rest, len(records)))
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
