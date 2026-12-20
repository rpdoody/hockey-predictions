'''Check whether games with a backup goalie explain where the model misses. Analysis only.

Fetches ESPN scoreboards for the dates of the logged games (cached) to find who started in goal.
The pick log is never changed.
'''
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.api.nhl_client import NHLClient  # noqa: E402
from src.utils.goalie_analysis import (  # noqa: E402
    NO_DATA, SITUATIONS, attach_starters, backup_share, goalie_situation, starters_for_dates, usual_goalies,
)
from src.utils.odds_storage import get_game_odds_history  # noqa: E402
from src.utils.pick_log import read_pick_log  # noqa: E402
from src.utils.rest_analysis import format_table, group_entries, summarize  # noqa: E402
from src.utils.scoring import build_entries, select_records  # noqa: E402

LOG_DIR = ROOT / 'data_files' / 'pick_log'
SCORES_PATH = ROOT / 'data_files' / 'results' / 'final_scores.json'


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--which', choices=['first', 'last'], default='last')
    parser.add_argument('--min-edge', type=float, default=0.03)
    args = parser.parse_args(argv)

    os.chdir(ROOT)
    rows = read_pick_log(LOG_DIR)
    if not rows or not SCORES_PATH.exists():
        print('Need a pick log and data_files/results/final_scores.json; run scripts/score_picks.py first.')
        return 1
    results = json.loads(SCORES_PATH.read_text())
    records = select_records(rows, args.which)
    starters = starters_for_dates(NHLClient(), (r['game_date'] for r in records if r.get('game_date')))
    records, from_scoreboard = attach_starters(records, starters)
    usual = usual_goalies(records)
    entries, pending = build_entries(records, results, get_game_odds_history, args.min_edge)
    by_game = {r.get('espn_game_id'): r for r in records}

    share = backup_share(records, usual)
    print('Scored games: {} ({} waiting on results).'.format(len(entries), pending))
    print('Starters found for {} of {} games from scoreboards; backup goalies started {} of team-games.'.format(
        from_scoreboard, len(records), 'n/a' if share is None else '{:.0%}'.format(share)))
    print('A backup is anyone other than the team\'s most frequent starter in this log.')
    print('miss = home result minus predicted home win probability; z = model miss / its expected noise (|z| > 2 is worth a look).')
    print('The market column uses the odds logged with each pick, often before starters were announced.')
    groups = group_entries(entries, by_game, lambda record: goalie_situation(record, usual))
    print('\n'.join(format_table('Who started in goal', groups, (*SITUATIONS, NO_DATA))))
    overall = summarize(entries)
    if overall['n']:
        print('\nAll games: model brier {:.4f}, market brier {:.4f}'.format(overall['model_brier'], overall['market_brier']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
