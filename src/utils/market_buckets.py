'''Moneyline games grouped by the market's win probability for the side the market favors.'''
from typing import List

from src.utils.performance import STAKE, _latest_entries, parse_american, win_profit

MARKET_BUCKETS = [(0.50, 0.55, '50-55%'), (0.55, 0.60, '55-60%'), (0.60, 0.65, '60-65%'), (0.65, 1.01, '65%+')]


def market_favorite_rows(entries: List[dict], scores: dict) -> List[dict]:
    '''One row per graded game: the side the market favors, its no-margin probability, the model's probability for
    that side, the logged price and the result. Rows have the same fields as ml_buckets.ml_pick_rows.'''
    rows = []
    for game_date in sorted({e.get('game_date') for e in entries if e.get('game_date')}):
        for away, home, entry in _latest_entries(entries, game_date):
            score = scores.get('{}|{}|{}'.format(game_date, home, away))
            fair_home, p_home = entry.get('fair_home_prob'), entry.get('home_win_prob_used')
            if score is None or fair_home is None or p_home is None:
                continue
            fav_home = fair_home >= 0.5
            won = (score['home_goals'] > score['away_goals']) == fav_home
            odds = parse_american(entry.get('home_ml' if fav_home else 'away_ml'))
            market_p = fair_home if fav_home else 1 - fair_home
            model_p = p_home if fav_home else 1 - p_home
            profit = None if odds is None else (win_profit(odds) if won else -STAKE)
            rows.append({'won': won, 'odds': odds, 'profit': profit, 'model_p': model_p,
                         'market_p': market_p, 'edge': model_p - market_p})
    return rows
