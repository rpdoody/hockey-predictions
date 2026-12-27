'''Moneyline results grouped by the market's win % for the side the market favors.'''
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent))
from footer import add_betting_oracle_footer
from src.utils.market_buckets import MARKET_BUCKETS, market_favorite_rows
from src.utils.ml_buckets import bucket_table
from src.utils.performance import STAKE, load_final_scores, load_pick_log, money

st.title('Moneyline picks by market win %')

rows = market_favorite_rows(load_pick_log(), load_final_scores())
if not rows:
    st.info('No graded moneyline games with market odds yet.')
else:
    table = bucket_table(rows, 'market_p', MARKET_BUCKETS, 'Market win %')
    st.markdown('**By the market win % for the side the market favors ({} graded games)**'.format(len(rows)))
    df = pd.DataFrame(table)
    for column in ('Actual win %', 'Avg model %', 'Avg market %'):
        df[column] = df[column].map(lambda v: 'n/a' if v is None else format(v, '.1%'))
    df['Profit'] = df['Profit'].map(money)
    df['ROI'] = df['ROI'].map(lambda v: 'n/a' if v is None else format(v, '+.1%'))
    st.dataframe(df, width='stretch', hide_index=True)
    st.caption(
        'Every graded game, on the side the market favors (no-margin probability of 50% or more), at the moneyline '
        'logged before the start and a flat ${:.0f}. Avg model % is the model probability for that same side. '
        'Compare Actual win % with Avg market % and Avg model % to see which probabilities were honest; ROI also '
        'depends on the price. Buckets with fewer than a few hundred games are mostly noise.'.format(STAKE)
    )

add_betting_oracle_footer()
