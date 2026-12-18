"""Bold bands for the model win % column."""
import pandas as pd

from src.utils.win_pct_style import (
    MARKET_BANDS, bold_model_win, bold_model_win_by_market, in_bands, is_bold_band, parse_pct,
)


def test_parse_pct_reads_displayed_text():
    assert parse_pct('60.0%') == 60.0
    assert parse_pct('n/a') is None
    assert parse_pct('') is None


def test_bold_bands():
    for points in (55.0, 57.3, 59.9, 65.0, 70.2):
        assert is_bold_band(points)
    for points in (None, 45.0, 50.0, 54.9, 60.0, 62.5, 64.9):
        assert not is_bold_band(points)


def test_styler_bolds_only_banded_cells():
    df = pd.DataFrame({'Pick': ['A', 'B', 'C', 'D'], 'Model win %': ['57.0%', '62.0%', 'n/a', '66.0%']})
    html = bold_model_win(df).to_html()
    assert html.count('font-weight: 700') == 2
    assert html.count('font-weight: 400') == 2


def test_frame_without_the_column_is_returned_unchanged():
    df = pd.DataFrame({'Pick': ['A']})
    assert bold_model_win(df) is df


def test_total_bands():
    bands = MARKET_BANDS['Total']
    for points in (50.0, 54.9, 55.0, 59.9):
        assert in_bands(points, bands)
    for points in (None, 44.9, 49.9, 60.0, 65.0):
        assert not in_bands(points, bands)


def test_puck_line_bands():
    bands = MARKET_BANDS['Puck line']
    for points in (40.0, 42.5, 44.9, 50.0, 59.9):
        assert in_bands(points, bands)
    for points in (None, 39.9, 45.0, 47.0, 49.9, 60.0):
        assert not in_bands(points, bands)


def test_each_row_uses_its_own_market_bands():
    df = pd.DataFrame({
        'Market': ['Total', 'Total', 'Puck line', 'Puck line', 'Puck line'],
        'Model win %': ['52.0%', '42.0%', '42.0%', '47.0%', '55.0%'],
    })
    html = bold_model_win_by_market(df).to_html()
    assert html.count('font-weight: 700') == 3
    assert html.count('font-weight: 400') == 2


def test_by_market_frame_missing_a_column_is_returned_unchanged():
    df = pd.DataFrame({'Model win %': ['52.0%']})
    assert bold_model_win_by_market(df) is df
