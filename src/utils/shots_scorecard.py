"""Grade saved shots-on-goal lines against final shot counts.

Each saved line is scored with the last snapshot taken before the game started, using a projection
built only from games before that date (the code the page uses), so hindsight does not flatter it.
Whole-number lines are skipped upstream because the model does not price pushes.
"""
import math
from datetime import datetime, timezone
from typing import Dict, List, Optional

from src.utils.shots_model import devig_two_way, prob_over
from src.utils.shots_projector import DEFAULT_DISPERSION

MIN_EDGE = 0.03
BIG_EDGE = 0.10
EARLY_GAMES = 10
MIN_SAMPLE = 30
SCALES = [round(0.70 + 0.05 * k, 2) for k in range(9)]


def _ts(value) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def line_key(row: dict) -> tuple:
    return (row['event_id'], row['book'], row['player'], row['line'])


def _latest_before_start(rows: List[dict], closing: bool) -> Dict[tuple, dict]:
    latest: Dict[tuple, tuple] = {}
    for row in rows:
        label = row.get('label')
        if label == 'test' or (label == 'close') != closing:
            continue
        snap, start = _ts(row.get('snapshot_ts')), _ts(row.get('commence_time'))
        if snap is None or start is None or snap > start:
            continue
        key = line_key(row)
        if key not in latest or snap > latest[key][0]:
            latest[key] = (snap, row)
    return {key: value[1] for key, value in latest.items()}


def pick_lines(rows: List[dict]) -> List[dict]:
    """The newest non-closing snapshot taken before the start, for each book, player and line."""
    chosen = _latest_before_start(rows, closing=False)
    return sorted(chosen.values(), key=lambda r: (r['commence_time'], r['player'], r['book']))


def close_lines(rows: List[dict]) -> Dict[tuple, dict]:
    """The newest snapshot labelled 'close' taken before the start."""
    return _latest_before_start(rows, closing=True)


def grade_edges(edges: List[dict], actuals: dict, closes: Optional[dict] = None, min_edge: float = MIN_EDGE) -> List[dict]:
    """Attach the final shot count, the simulated 1-unit bet and closing-line value to each scored line."""
    graded = []
    for edge in edges:
        actual = actuals.get((edge['event_id'], edge['player']))
        if actual is None:
            continue
        went_over = actual > edge['line']
        row = dict(edge, actual=actual, outcome=int(went_over), bet=edge['best_edge'] >= min_edge,
                   bet_result=None, profit=None, clv=None)
        if row['bet']:
            won = went_over if edge['best_side'] == 'Over' else not went_over
            price = edge['best_price']
            payout = price / 100.0 if price > 0 else 100.0 / -price
            row['bet_result'] = 'win' if won else 'loss'
            row['profit'] = payout if won else -1.0
        close = (closes or {}).get(line_key(edge))
        if close and close.get('over_price') is not None and close.get('under_price') is not None:
            fair = devig_two_way(close['over_price'], close['under_price'])
            if edge['best_side'] == 'Over':
                row['clv'] = fair['p_over'] - edge['market_p_over']
            else:
                row['clv'] = fair['p_under'] - (1.0 - edge['market_p_over'])
        graded.append(row)
    return graded


def _log_loss(pairs: list) -> Optional[float]:
    if not pairs:
        return None
    total = 0.0
    for p, y in pairs:
        p = min(max(p, 1e-6), 1 - 1e-6)
        total += -(y * math.log(p) + (1 - y) * math.log(1 - p))
    return total / len(pairs)


def blend_weight(rows: List[dict], step: float = 0.1) -> Optional[dict]:
    """Weight on the model (rest on the market) that minimises log loss on the over outcome."""
    if len(rows) < MIN_SAMPLE:
        return None
    results = []
    for k in range(int(round(1 / step)) + 1):
        w = k * step
        results.append((w, _log_loss([(w * r['model_p_over'] + (1 - w) * r['market_p_over'], r['outcome']) for r in rows])))
    best = min(results, key=lambda x: x[1])
    return {'n': len(rows), 'best_weight': round(best[0], 2), 'log_loss_best': best[1],
            'log_loss_model': results[-1][1], 'log_loss_market': results[0][1]}


def _rescaled(rows: List[dict], scale: float, dispersion: float) -> List[dict]:
    """Copies of the rows with the model's mean multiplied by `scale` and the over probability recomputed."""
    return [dict(r, model_p_over=prob_over(r['model_mean'] * scale, dispersion, float(r['line']))) for r in rows]


def scale_sweep(rows: List[dict], dispersion: float = DEFAULT_DISPERSION) -> Optional[dict]:
    """Log loss if every projection were multiplied by each scale. Fitted on the lines it scores, so optimistic."""
    if len(rows) < MIN_SAMPLE:
        return None
    results = []
    for scale in SCALES:
        scaled = _rescaled(rows, scale, dispersion)
        blend = blend_weight(scaled)
        results.append({
            'scale': scale, 'log_loss_model': _log_loss([(r['model_p_over'], r['outcome']) for r in scaled]),
            'best_weight': blend['best_weight'], 'log_loss_best': blend['log_loss_best'],
        })
    return {'n': len(rows), 'results': results,
            'mean_ratio': sum(r['actual'] for r in rows) / sum(r['model_mean'] for r in rows)}


def walk_forward_scale(rows: List[dict], dispersion: float = DEFAULT_DISPERSION) -> Optional[dict]:
    """Score each line with a scale fitted only on lines from earlier games (actual shots / projected shots)."""
    ordered = sorted(rows, key=lambda r: r['commence_time'])
    scored, scales = [], []
    for row in ordered:
        past = [r for r in ordered if r['commence_time'] < row['commence_time']]
        if len(past) < MIN_SAMPLE:
            continue
        scale = sum(r['actual'] for r in past) / sum(r['model_mean'] for r in past)
        scored.append(dict(row, model_p_over=prob_over(row['model_mean'] * scale, dispersion, float(row['line']))))
        scales.append(scale)
    if len(scored) < MIN_SAMPLE:
        return None
    blend = blend_weight(scored)
    return {
        'n': len(scored), 'latest_scale': scales[-1],
        'log_loss_scaled': _log_loss([(r['model_p_over'], r['outcome']) for r in scored]),
        'log_loss_raw': _log_loss([(prob_over(r['model_mean'], dispersion, float(r['line'])), r['outcome']) for r in scored]),
        'log_loss_market': _log_loss([(r['market_p_over'], r['outcome']) for r in scored]),
        'best_weight': blend['best_weight'], 'log_loss_best': blend['log_loss_best'],
    }


def calibration(rows: List[dict], bins: int = 5) -> List[dict]:
    items = sorted(rows, key=lambda r: r['model_p_over'])
    if not items:
        return []
    size = max(1, math.ceil(len(items) / bins))
    table = []
    for i in range(0, len(items), size):
        chunk = items[i:i + size]
        n = len(chunk)
        table.append({
            'bin': len(table) + 1, 'n': n,
            'model_p': sum(r['model_p_over'] for r in chunk) / n,
            'market_p': sum(r['market_p_over'] for r in chunk) / n,
            'actual': sum(r['outcome'] for r in chunk) / n,
        })
    return table


def summarize(name: str, rows: List[dict]) -> dict:
    bets = [r for r in rows if r['bet_result']]
    wins = sum(r['bet_result'] == 'win' for r in bets)
    profit = sum(r['profit'] for r in bets)
    clvs = [r['clv'] for r in bets if r['clv'] is not None]
    n = len(rows)
    return {
        'segment': name, 'lines': n,
        'log_loss_model': _log_loss([(r['model_p_over'], r['outcome']) for r in rows]),
        'log_loss_market': _log_loss([(r['market_p_over'], r['outcome']) for r in rows]),
        'model_mean': sum(r['model_mean'] for r in rows) / n if n else None,
        'actual_mean': sum(r['actual'] for r in rows) / n if n else None,
        'bets': len(bets), 'wins': wins, 'losses': len(bets) - wins, 'profit': profit,
        'roi': profit / len(bets) if bets else None,
        'avg_clv': sum(clvs) / len(clvs) if clvs else None, 'clv_bets': len(clvs),
    }


def build_scorecard(graded: List[dict], generated_at: str, recent: int = 40) -> dict:
    segments = [summarize('All lines', graded)]
    for book in sorted({r['book'] for r in graded}):
        segments.append(summarize(book, [r for r in graded if r['book'] == book]))
    segments.append(summarize('Under {} games played'.format(EARLY_GAMES), [r for r in graded if (r.get('games') or 0) < EARLY_GAMES]))
    segments.append(summarize('{}+ games played'.format(EARLY_GAMES), [r for r in graded if (r.get('games') or 0) >= EARLY_GAMES]))
    segments.append(summarize('Edge {:.0%}+'.format(BIG_EDGE), [r for r in graded if r['best_edge'] >= BIG_EDGE]))
    bets = sorted((r for r in graded if r['bet_result']), key=lambda r: r['commence_time'], reverse=True)[:recent]
    return {
        'generated_at': generated_at, 'lines_scored': len(graded), 'min_edge': MIN_EDGE,
        'segments': segments, 'blend': blend_weight(graded), 'calibration': calibration(graded),
        'scale_sweep': scale_sweep(graded), 'walk_forward': walk_forward_scale(graded),
        'recent_bets': [{
            'commence_time': r['commence_time'], 'game': r['game'], 'player': r['player'], 'book': r['book'],
            'line': r['line'], 'side': r['best_side'], 'price': r['best_price'], 'edge': r['best_edge'],
            'model_mean': r['model_mean'], 'actual': r['actual'], 'result': r['bet_result'], 'profit': r['profit'],
        } for r in bets],
    }
