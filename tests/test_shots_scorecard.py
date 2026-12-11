import json

from src.utils.shots_scorecard import (
    blend_weight, build_scorecard, calibration, close_lines, grade_edges, pick_lines,
)


def snap(ts, label='open', line=2.5, over=-110, under=-110, book='DraftKings', start='2026-12-11T00:00:00Z'):
    return {'event_id': 'e1', 'book': book, 'player': 'A B', 'line': line, 'over_price': over, 'under_price': under,
            'snapshot_ts': ts, 'commence_time': start, 'label': label, 'home_team': 'H', 'away_team': 'A'}


def edge(side='Over', price=110, edge_=0.05, model_p=0.6, market_p=0.5, line=2.5):
    return {'event_id': 'e1', 'book': 'DraftKings', 'player': 'A B', 'line': line, 'game': 'A at H',
            'commence_time': '2026-12-11T00:00:00Z', 'best_side': side, 'best_price': price, 'best_edge': edge_,
            'model_p_over': model_p, 'market_p_over': market_p, 'model_mean': 2.9, 'games': 12}


def test_pick_lines_uses_latest_snapshot_before_start_and_skips_close_and_test():
    rows = [
        snap('2026-12-10T18:00:00Z'), snap('2026-12-10T22:00:00Z', over=-120),
        snap('2026-12-11T00:30:00Z', over=-200), snap('2026-12-10T23:00:00Z', label='test'),
        snap('2026-12-10T23:30:00Z', label='close', over=-130),
    ]
    picked = pick_lines(rows)
    assert len(picked) == 1 and picked[0]['over_price'] == -120
    assert list(close_lines(rows).values())[0]['over_price'] == -130


def test_grade_over_win_and_under_loss_and_skip_ungraded():
    actuals = {('e1', 'A B'): 4}
    win = grade_edges([edge('Over', 110)], actuals)[0]
    assert win['bet_result'] == 'win' and abs(win['profit'] - 1.1) < 1e-9
    loss = grade_edges([edge('Under', -120)], actuals)[0]
    assert loss['bet_result'] == 'loss' and loss['profit'] == -1.0
    assert grade_edges([edge()], {}) == []
    small = grade_edges([edge(edge_=0.01)], actuals)[0]
    assert small['bet_result'] is None and small['profit'] is None


def test_clv_positive_when_close_moves_toward_the_bet():
    closes = {('e1', 'DraftKings', 'A B', 2.5): snap('2026-12-10T23:30:00Z', label='close', over=-150, under=130)}
    row = grade_edges([edge('Over')], {('e1', 'A B'): 3}, closes)[0]
    assert row['clv'] > 0


def test_blend_prefers_market_when_model_is_noise_and_calibration_bins():
    rows = []
    for i in range(100):
        rows.append({'model_p_over': 0.2 + 0.6 * ((i * 37) % 100) / 100, 'market_p_over': 0.5, 'outcome': i % 2,
                     'model_mean': 2.8, 'actual': 3, 'best_edge': 0.0, 'book': 'DraftKings', 'games': 12})
    assert blend_weight(rows)['best_weight'] <= 0.1
    assert blend_weight(rows[:10]) is None
    table = calibration(rows)
    assert len(table) == 5 and sum(t['n'] for t in table) == 100


def test_scorecard_is_json_serialisable():
    graded = grade_edges([edge('Over', 110)], {('e1', 'A B'): 4})
    card = build_scorecard(graded, '2026-12-11T12:00:00Z')
    assert card['lines_scored'] == 1 and card['segments'][0]['bets'] == 1
    json.dumps(card)
