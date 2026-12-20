'''Walk-forward test of a home-ice and rest correction applied on top of the model's win probability.

Analysis only. Nothing here changes the model or the recommendations.
'''
import math
from typing import Dict, List, Optional

import numpy as np

CLIP = 1e-6
FEATURES = {
    'model as is': None,
    'home ice': [],
    'home ice + rest': ['home_b2b', 'away_b2b'],
}


def _logit(p):
    p = np.clip(np.asarray(p, dtype=float), CLIP, 1 - CLIP)
    return np.log(p / (1 - p))


def _sigmoid(z):
    return 1 / (1 + np.exp(-z))


def build_rows(entries: List[dict], records_by_game: Dict[str, dict]) -> List[dict]:
    '''One row per scored game that has both the model and market probability.'''
    rows = []
    for entry in entries:
        if entry.get('p_used') is None or entry.get('p_market') is None:
            continue
        record = records_by_game.get(entry.get('game_id')) or {}
        rows.append({
            'date': entry['date'],
            'segment': entry.get('segment'),
            'y': entry['home_won'],
            'p': entry['p_used'],
            'market': entry['p_market'],
            'home_b2b': 1.0 if record.get('home_back_to_back') else 0.0,
            'away_b2b': 1.0 if record.get('away_back_to_back') else 0.0,
        })
    return sorted(rows, key=lambda r: r['date'])


def _design(rows: List[dict], names: List[str]):
    return np.array([[1.0] + [r[n] for n in names] for r in rows])


def fit(rows: List[dict], names: List[str], l2: float = 1.0) -> np.ndarray:
    '''Logistic correction on the model's log-odds. The intercept is the home-ice shift, unpenalized.'''
    X = _design(rows, names)
    y = np.array([r['y'] for r in rows], dtype=float)
    offset = _logit([r['p'] for r in rows])
    penalty = np.full(X.shape[1], l2)
    penalty[0] = 0.0
    w = np.zeros(X.shape[1])
    for _ in range(30):
        p = _sigmoid(offset + X @ w)
        grad = X.T @ (y - p) - penalty * w
        hess = (X * (p * (1 - p))[:, None]).T @ X + np.diag(penalty) + 1e-9 * np.eye(X.shape[1])
        step = np.linalg.solve(hess, grad)
        w += step
        if np.max(np.abs(step)) < 1e-8:
            break
    return w


def predict(rows: List[dict], names: List[str], w: np.ndarray) -> np.ndarray:
    return _sigmoid(_logit([r['p'] for r in rows]) + _design(rows, names) @ w)


def walk_forward(rows: List[dict], min_train: int = 150, l2: float = 1.0) -> dict:
    '''Predict each date using only games from earlier dates, for every model in FEATURES.'''
    scored, preds = [], {name: [] for name in FEATURES}
    for day in sorted({r['date'] for r in rows}):
        train = [r for r in rows if r['date'] < day]
        test = [r for r in rows if r['date'] == day]
        if len(train) < min_train:
            continue
        scored.extend(test)
        for name, names in FEATURES.items():
            if names is None:
                preds[name].extend(r['p'] for r in test)
            else:
                preds[name].extend(predict(test, names, fit(train, names, l2)))
    preds['market'] = [r['market'] for r in scored]
    return {'rows': scored, 'preds': {k: np.array(v) for k, v in preds.items()}}


def brier_terms(p, y) -> np.ndarray:
    return (np.asarray(p, dtype=float) - np.asarray(y, dtype=float)) ** 2


def log_loss(p, y) -> float:
    p = np.clip(np.asarray(p, dtype=float), CLIP, 1 - CLIP)
    y = np.asarray(y, dtype=float)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def paired_gain(base, other, y) -> Optional[tuple]:
    '''Mean Brier improvement of `other` over `base` and its standard error. Positive means other is better.'''
    diff = brier_terms(base, y) - brier_terms(other, y)
    if len(diff) < 2:
        return None
    return float(diff.mean()), float(diff.std(ddof=1) / math.sqrt(len(diff)))


def format_report(result: dict, final: Dict[str, np.ndarray], l2: float) -> str:
    rows, preds = result['rows'], result['preds']
    y = [r['y'] for r in rows]
    lines = ['{} games predicted out of sample (each date uses only earlier games; ridge {}).'.format(len(rows), l2),
             '{:<18}{:>9}{:>10}{:>14}{:>9}'.format('', 'brier', 'log loss', 'gain vs as is', 'se')]
    for name in [*FEATURES, 'market']:
        p = preds[name]
        gain = paired_gain(preds['model as is'], p, y)
        extra = '' if name == 'model as is' or gain is None else '{:>+14.4f}{:>9.4f}'.format(*gain)
        lines.append('{:<18}{:>9.4f}{:>10.4f}{}'.format(name, brier_terms(p, y).mean(), log_loss(p, y), extra))
    lines.append('Gain is the Brier improvement over the model as is; a gain under 2 standard errors is not distinguishable from noise.')
    lines.append('')
    lines.append('Fitted on all {} games:'.format(final['n']))
    shift = final['home ice'][0]
    lines.append('  home ice shift: {:+.3f} log-odds ({:+.1f} points at an even game)'.format(shift, 100 * (_sigmoid(shift) - 0.5)))
    w = final['home ice + rest']
    lines.append('  with rest: home ice {:+.3f}, home back-to-back {:+.3f}, away back-to-back {:+.3f}'.format(*w))
    return '\n'.join(lines)


def final_fits(rows: List[dict], l2: float = 1.0) -> Dict[str, np.ndarray]:
    out = {'n': len(rows)}
    for name, names in FEATURES.items():
        if names is not None:
            out[name] = fit(rows, names, l2)
    return out
