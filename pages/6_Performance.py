'''Model performance: daily picks, running dollar total, and logged predictions scored against the market.'''
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent))
from footer import add_betting_oracle_footer
from src.utils.odds_storage import get_game_odds_history
from src.utils.totals_puckline import alt_total, grade_games, summarize, MIN_EDGE
from src.utils.totals_diagnostics import blend_weight, calibration_table, total_bias, tune_goal_scale
from src.utils.daily_goals import daily_goal_projection
from src.utils.day_record import day_record
from src.utils.gap_stats import gap_summary, log_loss_gaps
from src.utils.ml_buckets import (
    EDGE_BUCKETS, LINE_EDGE_BUCKETS, MODEL_BUCKETS, PICK_BUCKETS, bucket_table, market_pick_rows, ml_pick_rows,
)
from src.utils.performance import (
    SEGMENT_LABELS, STAKE, daily_summary, day_summary, ledger_totals, load_final_scores, load_pick_log,
    load_scorecard, money, pick_ledger, picks_for_date, segment_rows, verdict,
)
from src.utils.win_pct_style import bold_model_win, bold_model_win_by_market

st.title('📈 Performance Tracker')

entries = load_pick_log()
scores = load_final_scores()

st.subheader('Daily picks')
yesterday = (datetime.now(ZoneInfo('America/New_York')) - timedelta(days=1)).date()
chosen = st.date_input('Game date', value=yesterday)
rows = picks_for_date(entries, scores, chosen.isoformat())
st.write(day_summary(rows))
if rows:
    st.dataframe(bold_model_win(pd.DataFrame(rows)), width='stretch', hide_index=True)
st.caption(
    'The pick is the side the blended model favors, using the last prediction logged before '
    'the game started. Odds are the moneyline logged for that side at the same time. Edge is the '
    'model probability minus the market probability with the margin removed. Win/loss is on the '
    'final score, so it works from the first game, but a few games say very little about model quality. '
    'Model win % is bold when it is 55-60% or 65% and up.'
)

st.divider()
st.subheader('Goals projected for the day')
goal_day = st.date_input('Projection date', value=datetime.now(ZoneInfo('America/New_York')).date(), key='goals_day')
day_goals = daily_goal_projection(entries, scores, goal_day.isoformat(), get_game_odds_history)
if not day_goals['games']:
    st.info('No projections have been logged for this date yet.')
else:
    goal_cols = st.columns(4)
    goal_cols[0].metric('Projected goals', '{:.1f}'.format(day_goals['projected']), help='Sum of the expected goals logged for every game on the date.')
    if day_goals['market_games']:
        goal_cols[1].metric('Market total', '{:.1f}'.format(day_goals['market']), help='Sum of the DraftKings total lines, for {} of {} games.'.format(day_goals['market_games'], len(day_goals['games'])))
        goal_cols[2].metric('Model minus market', '{:+.1f}'.format(day_goals['projected_where_market'] - day_goals['market']), help='Compares the same {} games on both sides.'.format(day_goals['market_games']))
    else:
        goal_cols[1].metric('Market total', 'n/a')
        goal_cols[2].metric('Model minus market', 'n/a')
    if day_goals['finals']:
        goal_cols[3].metric('Actual so far', str(day_goals['actual']), delta='{:+.1f} vs projected'.format(day_goals['actual'] - day_goals['projected_where_final']), delta_color='off', help='{} of {} games final; shootout goals not counted.'.format(day_goals['finals'], len(day_goals['games'])))
    else:
        goal_cols[3].metric('Actual so far', 'n/a')
    with st.expander('Game by game'):
        st.dataframe(pd.DataFrame([{
            'Game': g['game'], 'Basis': g['basis'], 'Projected': round(g['projected'], 2),
            'Market': 'n/a' if g['market'] is None else g['market'],
            'Actual': '' if g['actual'] is None else g['actual'],
        } for g in day_goals['games']]), width='stretch', hide_index=True)
    st.caption(
        'Projected goals use each game\'s last logged projection before the start (the early blend while teams have played '
        'under 20 games). These expected totals have not been validated, so read the gap to the market as a lean, not a forecast.'
    )

st.divider()
st.subheader('Running total at ${:.0f} per pick'.format(STAKE))
ledger = pick_ledger(entries, scores)
if not ledger:
    st.info('No graded picks yet. This section fills in after the first scored games.')
else:
    totals = ledger_totals(ledger)
    col1, col2, col3, col4 = st.columns(4)
    col1.metric('Record', '{}-{}'.format(totals['wins'], totals['losses']))
    col2.metric('Profit', money(totals['profit']))
    col3.metric('Staked', '${:,.0f}'.format(totals['staked']))
    col4.metric('ROI', 'n/a' if totals['roi'] is None else '{:+.1%}'.format(totals['roi']))

    daily = daily_summary(ledger)
    st.line_chart(pd.DataFrame(daily).set_index('Date')[['Running total']])
    table = pd.DataFrame(daily)
    table['Day P/L'] = table['Day P/L'].map(money)
    table['Running total'] = table['Running total'].map(money)
    st.dataframe(table.iloc[::-1], width='stretch', hide_index=True)

    note = (
        'A flat ${:.0f} on every predicted winner, at the moneyline logged before the game '
        'started, whether the pick was the favorite or the underdog. This is every pick, not only '
        'the edge-filtered simulated bets in the table below.'
    ).format(STAKE)
    if totals['unpriced']:
        note += ' {} graded pick(s) had no logged moneyline: they count in the record but not in the dollars.'.format(
            totals['unpriced'])
    st.caption(note)

st.divider()
st.subheader('Moneyline picks by model win %')
ml_rows = ml_pick_rows(entries, scores)
if not ml_rows:
    st.info('No graded moneyline picks yet.')
else:
    for title, key, buckets, label in (
        ('By the model\'s win % for the pick', 'model_p', MODEL_BUCKETS, 'Model win %'),
        ('By edge over the market (model % minus no-margin market %)', 'edge', EDGE_BUCKETS, 'Edge'),
    ):
        bucket_rows = bucket_table(ml_rows, key, buckets, label)
        st.markdown('**{}**'.format(title))
        if not bucket_rows:
            st.caption('No picks in these buckets yet.')
            continue
        bucket_df = pd.DataFrame(bucket_rows)
        for column in ('Actual win %', 'Avg model %', 'Avg market %'):
            bucket_df[column] = bucket_df[column].map(lambda v: 'n/a' if v is None else format(v, '.1%'))
        bucket_df['Profit'] = bucket_df['Profit'].map(money)
        bucket_df['ROI'] = bucket_df['ROI'].map(lambda v: 'n/a' if v is None else format(v, '+.1%'))
        st.dataframe(bucket_df, width='stretch', hide_index=True)
    st.caption(
        'Every graded pick, the side the model favors, at the moneyline logged before the start and a flat ${:.0f}. '
        'Compare Actual win % with Avg model % and Avg market % to see which probabilities were honest; ROI also depends '
        'on the price. Buckets with fewer than a few hundred picks are mostly noise.'.format(STAKE)
    )

st.divider()
st.subheader('Is the model beating the market?')
report = load_scorecard()
if report is None or not report.get('games_scored'):
    st.info(
        'No scored games yet. Every upcoming game is logged before it starts, and the '
        'scorer fills this section in once those games finish.'
    )
    if report is not None:
        st.caption('Games logged so far: {}, waiting on results: {}.'.format(
            report.get('games_logged', 0), report.get('games_pending', 0)))
else:
    st.caption('Last updated {}. Results come from the daily scorer.'.format(
        report.get('generated_at', 'unknown')))

    col1, col2, col3 = st.columns(3)
    col1.metric('Games logged before start', report['games_logged'])
    col2.metric('Scored', report['games_scored'])
    col3.metric('Waiting on results', report['games_pending'])

    st.write(verdict(report, gap=gap_summary(log_loss_gaps(entries, scores))))
    st.dataframe(pd.DataFrame(segment_rows(report)), width='stretch', hide_index=True)

    st.caption(
        'Log loss and Brier score measure probability quality; lower is better, and the market '
        'column is the bookmaker price with the margin removed. Simulated bets are 1-unit flat '
        'stakes at the logged price on games where the blended model shows at least a 3% edge. '
        'Closing-line value is how far the market moved toward the pick by the last price before '
        'the start. Small samples are mostly noise: judge log loss and closing-line value first, '
        'and ROI only after several hundred bets.'
    )

st.divider()
st.subheader('Totals and puck lines')
market_rows = grade_games(entries, scores, get_game_odds_history)
market_table = summarize(market_rows)
waiting = sum(r['status'] == 'pending' for r in market_rows)
unclear = sum(r['status'] == 'ungradable' for r in market_rows)

st.markdown('**Upcoming (before the game)**')
today = datetime.now(ZoneInfo('America/New_York')).date().isoformat()
upcoming = sorted(
    (r for r in market_rows
     if r['status'] == 'pending' and r['date'] >= today
     and r['stage'] == SEGMENT_LABELS['established']
     and r['edge'] >= MIN_EDGE),
    key=lambda r: (r['date'], -r['edge']),
)


def picked_side_probs(row):
    '''Model and market win % for the side being bet; the stored values are for the Over or home side.'''
    if row['model_p'] >= row['market_p']:
        return row['model_p'], row['market_p']
    return 1 - row['model_p'], 1 - row['market_p']


def line_text(value):
    '''Line without trailing zeros: 6.5, -1.5, 6.'''
    try:
        return format(float(value), 'g')
    except (TypeError, ValueError):
        return '' if value is None else str(value)


ALT_LABEL = 'Total (alt, est.)'


def upcoming_table_rows(bets):
    '''One row per upcoming bet, with an estimated alternate-total row right under each Total.'''
    table_rows = []
    for r in bets:
        table_rows.append({
            'Date': r['date'], 'Game': r['game'], 'Market': r['market'], 'Bet': r['bet_side'],
            'Line': line_text(r['line']), 'Odds': format(r['bet_odds'], '+d'),
            'Model win %': format(picked_side_probs(r)[0], '.1%'),
            'Market win %': format(picked_side_probs(r)[1], '.1%'),
            'Edge': format(r['edge'], '+.1%'), 'Stage': r['stage'],
        })
        alt = alt_total(r)
        if alt:
            table_rows.append({
                'Date': r['date'], 'Game': r['game'], 'Market': ALT_LABEL, 'Bet': alt['bet_side'],
                'Line': line_text(alt['line']), 'Odds': 'n/a',
                'Model win %': format(alt['model_p'], '.1%'),
                'Market win %': format(alt['market_p'], '.1%'),
                'Edge': format(alt['model_p'] - alt['market_p'], '+.1%'), 'Stage': r['stage'],
            })
    return table_rows


if upcoming:
    st.dataframe(bold_model_win_by_market(pd.DataFrame(upcoming_table_rows(upcoming))), width='stretch', hide_index=True)
    st.caption(
        'Simulated and unvalidated. Odds come from the last snapshot saved when the pick was logged, so confirm '
        'the current line and price before betting. Only games where both teams have played 20 or more games are shown. '
        'Model win % is bold in the bands that have paid off so far: 50-60% for totals, 40-45% and 50-60% for puck lines. '
        'The alt row under each Total moves the line one goal toward the bet (Over 6.5 shows Over 5.5, Under 6.5 shows '
        'Under 7.5). Its model % is computed from the same expected goals; its market % is an estimate, not a quote, built '
        'by fitting the goal distribution to the main line price, and there is no alt price, so odds show n/a.'
    )
else:
    st.info('No upcoming totals or puck-line bets meet the edge threshold yet.')

prior_day = yesterday.isoformat()
prior_record = day_record(market_rows, prior_day, stage=SEGMENT_LABELS['established'])
st.markdown('**Yesterday ({})**'.format(prior_day))
record_cols = st.columns(2)
for col, market in zip(record_cols, ('Total', 'Puck line')):
    rec = prior_record[market]
    if not rec['bets']:
        col.metric(market, 'No bets')
    else:
        col.metric(
            market, '{}-{}-{}'.format(rec['wins'], rec['losses'], rec['pushes']),
            delta=money(rec['profit']), help='Wins-losses-pushes and profit on simulated bets (20+ games played) for {}.'.format(prior_day),
        )

bet_days = sorted(
    {r['date'] for r in market_rows if r['bet_result'] and r['stage'] == SEGMENT_LABELS['established']},
    reverse=True,
)
st.markdown('**Bets by day**')
if not bet_days:
    st.caption('No graded simulated bets yet.')
else:
    bet_day = st.selectbox('Game date', bet_days, key='bets_by_day')
    day_bets = sorted(
        (r for r in market_rows
         if r['date'] == bet_day and r['bet_result'] and r['stage'] == SEGMENT_LABELS['established']),
        key=lambda r: (r['market'], -r['edge']),
    )
    day_rec = day_record(market_rows, bet_day, stage=SEGMENT_LABELS['established'])
    for col, market in zip(st.columns(2), ('Total', 'Puck line')):
        rec = day_rec[market]
        if not rec['bets']:
            col.metric(market, 'No bets')
        else:
            col.metric(
                market, '{}-{}-{}'.format(rec['wins'], rec['losses'], rec['pushes']),
                delta=money(rec['profit']), help='Wins-losses-pushes and profit on simulated bets (20+ games played) for {}.'.format(bet_day),
            )
    st.dataframe(bold_model_win_by_market(pd.DataFrame([{
        'Game': r['game'], 'Market': r['market'], 'Bet': r['bet_side'],
        'Line': line_text(r['line']), 'Odds': format(r['bet_odds'], '+d'),
        'Model win %': format(picked_side_probs(r)[0], '.1%'),
        'Market win %': format(picked_side_probs(r)[1], '.1%'),
        'Edge': format(r['edge'], '+.1%'), 'Result': r['bet_result'].title(),
        'Profit': money(r['profit']),
    } for r in day_bets])), width='stretch', hide_index=True)
    st.caption('Only dates with graded simulated bets are listed. Games where both teams have played 20 or more games.')

if not market_table:
    st.info('No graded totals or puck lines yet. This fills in once games with saved odds have final scores.')
else:
    market_df = pd.DataFrame(market_table)
    hidden_segments = {SEGMENT_LABELS['prior_only'], SEGMENT_LABELS['early']}
    market_df = market_df[~market_df['Segment'].isin(hidden_segments)]
    market_df['Profit'] = market_df['Profit'].map(money)
    market_df['ROI'] = market_df['ROI'].map(lambda v: 'n/a' if v is None else format(v, '+.1%'))
    st.dataframe(
        market_df, width='stretch', hide_index=True,
        column_config={
            'Log loss: model': st.column_config.NumberColumn('Log loss: model', format='%.4f'),
            'Log loss: market': st.column_config.NumberColumn('Log loss: market', format='%.4f'),
        },
    )
    st.caption(
        'Last-season-ratings and under-20-games segments are hidden because those games no longer get '
        'recommendations. Their results are still logged and counted in All games and in the simulated bets list.'
    )
    placed = [r for r in market_rows if r['bet_result']]
    if placed:
        with st.expander('Simulated bets ({})'.format(len(placed))):
            st.dataframe(pd.DataFrame([{
                'Date': r['date'], 'Game': r['game'], 'Market': r['market'], 'Line': line_text(r['line']),
                'Bet': r['bet_side'], 'Odds': format(r['bet_odds'], '+d'),
                'Edge': format(r['edge'], '+.1%'), 'Result': r['bet_result'].title(),
                'Profit': money(r['profit']),
            } for r in placed]), width='stretch', hide_index=True)

    st.markdown('**Totals and puck lines by model %**')
    only_established = st.checkbox(
        'Only games where both teams have played 20+ games', value=True, key='pick_buckets_established')
    bucket_stage = SEGMENT_LABELS['established'] if only_established else None
    for market in ('Total', 'Puck line'):
        pick_rows = market_pick_rows(market_rows, market, bucket_stage)
        st.markdown('{} ({} graded games)'.format(market, len(pick_rows)))
        if not pick_rows:
            st.caption('No graded games yet.')
            continue
        for title, key, buckets, label in (
            ('By the model\'s win % for the side it likes', 'model_p', PICK_BUCKETS, 'Model win %'),
            ('By edge over the market', 'edge', LINE_EDGE_BUCKETS, 'Edge'),
        ):
            bucket_rows = bucket_table(pick_rows, key, buckets, label)
            st.caption(title)
            if not bucket_rows:
                continue
            bucket_df = pd.DataFrame(bucket_rows)
            for column in ('Actual win %', 'Avg model %', 'Avg market %'):
                bucket_df[column] = bucket_df[column].map(lambda v: 'n/a' if v is None else format(v, '.1%'))
            bucket_df['Profit'] = bucket_df['Profit'].map(money)
            bucket_df['ROI'] = bucket_df['ROI'].map(lambda v: 'n/a' if v is None else format(v, '+.1%'))
            st.dataframe(bucket_df, width='stretch', hide_index=True)
    st.caption(
        'Every graded game that did not push, on the side the model likes more than the market does, at the logged '
        'price and a flat ${:.0f}. This includes games below the 3% edge threshold, so it is wider than the simulated '
        'bets above. Compare Actual win % with Avg model % and Avg market %; small buckets are mostly noise.'.format(STAKE)
    )

if market_table:
    with st.expander('Diagnostics: where the model loses'):
        bias = total_bias(entries, scores, market_rows)
        if bias:
            b1, b2, b3 = st.columns(3)
            b1.metric('Model total', '{:.2f}'.format(bias['model_mean']), help='Mean expected goals per scored game ({} games).'.format(bias['n']))
            b2.metric('Actual total', '{:.2f}'.format(bias['actual_mean']), help='Mean goals per scored game; includes any shootout goal, so it reads slightly high.')
            market_mean = bias.get('market_line_mean')
            b3.metric('Market line', 'n/a' if market_mean is None else '{:.2f}'.format(market_mean), help='Mean DraftKings total on graded games only.')

        for market in ('Total', 'Puck line'):
            st.markdown('**{}**'.format(market))
            blend = blend_weight(market_rows, market)
            if blend is None:
                st.caption('Needs at least 30 decided games before a blend weight means anything.')
                continue
            st.write(
                'Best weight on the model: {:.0%} (the rest on the market). '
                'Log loss at that weight {:.4f}, model alone {:.4f}, market alone {:.4f}, over {} games.'.format(
                    blend['best_weight'], blend['log_loss_best'], blend['log_loss_model'],
                    blend['log_loss_market'], blend['n']))
            calib = calibration_table(market_rows, market)
            if calib:
                calib_df = pd.DataFrame(calib).rename(columns={
                    'bin': 'Bin', 'n': 'Games', 'model_p': 'Model', 'market_p': 'Market', 'actual': 'Actual'})
                st.dataframe(
                    calib_df, width='stretch', hide_index=True,
                    column_config={c: st.column_config.NumberColumn(c, format='%.3f') for c in ('Model', 'Market', 'Actual')})

        if st.button('Test goal-rate scales (slow)', key='tune_scale'):
            for market in ('Total', 'Puck line'):
                tuned = tune_goal_scale(entries, scores, get_game_odds_history, market)
                st.markdown('**{}**'.format(market))
                st.dataframe(pd.DataFrame(tuned).rename(columns={'scale': 'Goal scale', 'n': 'Games', 'log_loss': 'Log loss'}),
                             width='stretch', hide_index=True)
        st.caption(
            'Calibration bins hold equal numbers of games, sorted by the model probability of the Over (totals) or the '
            'home side (puck line). If Actual tracks Market better than Model, the model is adding noise. '
            'The scale test multiplies both teams expected goals; a lower log loss away from 1.0 points to a goal-rate bias.'
        )

st.caption(
    'Expected goals come straight from the raw model, which has not been validated for totals or puck lines. '
    'Lower log loss is better; the model is only useful here if it beats the market column. '
    'Bets are simulated at ${:.0f} flat on the side with at least a 3% edge over the market with the margin removed, '
    'using DraftKings prices from the last odds snapshot at or before the pick was logged. '
    'Puck-line numbers saved before this tracking began are inferred (the moneyline favorite lays 1.5). '
    'Overtime goals count toward totals and shootout goals do not. '
    '{} games are waiting on results and {} could not be graded.'.format(STAKE, waiting, unclear)
)

add_betting_oracle_footer()
