"""Bold bands for the model win % column."""
import pandas as pd

from src.utils.win_pct_style import bold_model_win, is_bold_band, parse_pct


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
