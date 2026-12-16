"""Moneyline picks grouped by the model's win probability and by edge over the market."""
from typing import List, Optional

from src.utils.performance import STAKE, _latest_entries, parse_american, win_profit

MODEL_BUCKETS = [(0.50, 0.55, '50-55%'), (0.55, 0.60, '55-60%'), (0.60, 0.65, '60-65%'), (0.65, 1.01, '65%+')]
EDGE_BUCKETS = [(-1.0, 0.0, 'Below 0%'), (0.0, 0.03, '0 to 3%'), (0.03, 0.06, '3 to 6%'), (0.06, 1.0, '6%+')]


def ml_pick_rows(entries: List[dict], scores: dict) -> List[dict]:
    """One row per graded game: the side the model favors, its win probability, edge, price and result."""
    rows = []
    for game_date in sorted({e.get('game_date') for e in entries if e.get('game_date')}):
        for away, home, entry in _latest_entries(entries, game_date):
            score = scores.get('{}|{}|{}'.format(game_date, home, away))
            p_home = entry.get('home_win_prob_used')
            if score is None or p_home is None:
                continue
            pick_home = p_home >= 0.5
            won = (score['home_goals'] > score['away_goals']) == pick_home
            odds = parse_american(entry.get('home_ml' if pick_home else 'away_ml'))
            fair_home = entry.get('fair_home_prob')
            model_p = p_home if pick_home else 1 - p_home
            market_p = None if fair_home is None else (fair_home if pick_home else 1 - fair_home)
            profit = None if odds is None else (win_profit(odds) if won else -STAKE)
            rows.append({'won': won, 'odds': odds, 'profit': profit, 'model_p': model_p, 'market_p': market_p,
                         'edge': None if market_p is None else model_p - market_p})
    return rows


def bucket_table(rows: List[dict], key: str, buckets: list, label: str) -> List[dict]:
    """Record, win rate, average model and market probability, profit and ROI for each bucket of `key`."""
    out = []
    for low, high, name in buckets:
        group = [r for r in rows if r.get(key) is not None and low <= r[key] < high]
        if not group:
            continue
        priced = [r for r in group if r['profit'] is not None]
        wins = sum(r['won'] for r in group)
        markets = [r['market_p'] for r in group if r['market_p'] is not None]
        profit = sum(r['profit'] for r in priced)
        out.append({
            label: name, 'Picks': len(group), 'Record': '{}-{}'.format(wins, len(group) - wins),
            'Actual win %': wins / len(group), 'Avg model %': sum(r['model_p'] for r in group) / len(group),
            'Avg market %': sum(markets) / len(markets) if markets else None,
            'Profit': profit, 'ROI': profit / (STAKE * len(priced)) if priced else None,
        })
    return out


PICK_BUCKETS = [(0.0, 0.40, 'Under 40%'), (0.40, 0.45, '40-45%'), (0.45, 0.50, '45-50%'),
                (0.50, 0.55, '50-55%'), (0.55, 0.60, '55-60%'), (0.60, 1.01, '60%+')]
LINE_EDGE_BUCKETS = [(0.0, 0.01, '0 to 1%'), (0.01, 0.03, '1 to 3%'), (0.03, 0.06, '3 to 6%'), (0.06, 1.0, '6%+')]


def market_pick_rows(market_rows: List[dict], market: str, stage: Optional[str] = None) -> List[dict]:
    """Every graded, non-push game in a market, on the side the model likes more than the market does."""
    rows = []
    for r in market_rows:
        if r['market'] != market or r['status'] != 'graded' or r['outcome'] is None:
            continue
        if stage and r['stage'] != stage:
            continue
        side_a = r['model_p'] >= r['market_p']
        won = (r['outcome'] == 1) == side_a
        odds = r.get('bet_odds')
        rows.append({
            'won': won, 'odds': odds, 'edge': r['edge'],
            'profit': None if odds is None else (win_profit(odds) if won else -STAKE),
            'model_p': r['model_p'] if side_a else 1 - r['model_p'],
            'market_p': r['market_p'] if side_a else 1 - r['market_p'],
        })
    return rows
