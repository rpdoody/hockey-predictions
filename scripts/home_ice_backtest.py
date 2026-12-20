'''Walk-forward test of whether correcting for home-ice overrating (and rest) improves the model. Analysis only.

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
from src.utils.home_ice_backtest import build_rows, final_fits, format_report, walk_forward  # noqa: E402
from src.utils.odds_storage import get_game_odds_history  # noqa: E402
from src.utils.pick_log import read_pick_log  # noqa: E402
from src.utils.rest_analysis import fill_missing_rest  # noqa: E402
from src.utils.rest_days import team_game_dates  # noqa: E402
from src.utils.scoring import build_entries, select_records  # noqa: E402

LOG_DIR = ROOT / 'data_files' / 'pick_log'
SCORES_PATH = ROOT / 'data_files' / 'results' / 'final_scores.json'


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--which', choices=['first', 'last'], default='last')
    parser.add_argument('--min-edge', type=float, default=0.03)
    parser.add_argument('--min-train', type=int, default=150, help='games needed before the first prediction')
    parser.add_argument('--l2', type=float, default=1.0, help='ridge strength on the rest terms')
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
    if args.backfill_rest:
        client, cache = NHLClient(), {}
        records, _ = fill_missing_rest(records, lambda team, season: team_game_dates(client, team, season, cache))
    entries, pending = build_entries(records, results, get_game_odds_history, args.min_edge)
    games = build_rows(entries, {r.get('espn_game_id'): r for r in records})
    if len(games) <= args.min_train:
        print('Only {} scored games; need more than --min-train ({}).'.format(len(games), args.min_train))
        return 1
    print('Scored games: {} ({} waiting on results).'.format(len(games), pending))
    print(format_report(walk_forward(games, args.min_train, args.l2), final_fits(games, args.l2), args.l2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
