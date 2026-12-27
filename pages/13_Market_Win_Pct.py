'''Moneyline results grouped by the market's win % for each side of every game.'''
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent))
from footer import add_betting_oracle_footer
from src.utils.market_buckets import MARKET_BUCKETS, market_side_rows
from src.utils.ml_buckets import bucket_table
from src.utils.performance import STAKE, load_final_scores, load_pick_log, money

st.title('Moneyline results by market win %')

rows = market_side_rows(load_pick_log(), load_final_scores())
if not rows:
    st.info('No graded moneyline games with market odds yet.')
else:
    table = bucket_table(rows, 'market_p', MARKET_BUCKETS, 'Market win %')
    st.markdown('**By each side\'s market win % ({} graded games, {} sides)**'.format(len(rows) // 2, len(rows)))
    df = pd.DataFrame(table)
    for column in ('Actual win %', 'Avg model %', 'Avg market %'):
        df[column] = df[column].map(lambda v: 'n/a' if v is None else format(v, '.1%'))
    df['Profit'] = df['Profit'].map(money)
    df['ROI'] = df['ROI'].map(lambda v: 'n/a' if v is None else format(v, '+.1%'))
    st.dataframe(df, width='stretch', hide_index=True)
    st.caption(
        'Both sides of every graded game are counted, each in the bucket for its own no-margin market win %, with a '
        'flat ${:.0f} at the moneyline logged before the start. Buckets under 50% are the underdogs, so a game '
        'with a 58% favorite also puts its 42% underdog in the 42-44% row. Sides under 40% are not shown. '
        'Avg model % is the model probability for the same side. Buckets with fewer than a few hundred sides are '
        'mostly noise.'.format(STAKE)
    )

add_betting_oracle_footer()
