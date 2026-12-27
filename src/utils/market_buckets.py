'''Moneyline results grouped by the market's win probability for each side of every game.'''
from typing import List

from src.utils.performance import STAKE, _latest_entries, parse_american, win_profit

MARKET_BUCKETS = (
    [(round(0.40 + 0.02 * i, 2), round(0.42 + 0.02 * i, 2), '{}-{}%'.format(40 + 2 * i, 42 + 2 * i)) for i in range(15)]
    + [(0.70, 1.01, '70%+')]
)


def market_side_rows(entries: List[dict], scores: dict) -> List[dict]:
    '''Two rows per graded game, one for each side: that side's no-margin market probability, the model's
    probability for it, the logged moneyline for it and whether it won. Rows have the same fields as
    ml_buckets.ml_pick_rows, so ml_buckets.bucket_table works on them.'''
    rows = []
    for game_date in sorted({e.get('game_date') for e in entries if e.get('game_date')}):
        for away, home, entry in _latest_entries(entries, game_date):
            score = scores.get('{}|{}|{}'.format(game_date, home, away))
            fair_home, p_home = entry.get('fair_home_prob'), entry.get('home_win_prob_used')
            if score is None or fair_home is None or p_home is None:
                continue
            for side_home in (True, False):
                won = (score['home_goals'] > score['away_goals']) == side_home
                odds = parse_american(entry.get('home_ml' if side_home else 'away_ml'))
                market_p = fair_home if side_home else 1 - fair_home
                model_p = p_home if side_home else 1 - p_home
                profit = None if odds is None else (win_profit(odds) if won else -STAKE)
                rows.append({'won': won, 'odds': odds, 'profit': profit, 'model_p': model_p,
                             'market_p': market_p, 'edge': model_p - market_p})
    return rows
