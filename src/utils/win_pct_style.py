"""Bold the win % cells that fall in the bands that have paid off historically.

Daily picks (moneyline): bold Model win % from 55.0% up to (not including) 60.0%, and 65.0% or higher.
Daily picks (moneyline): bold Market win % from 44.0% to 48.0%, 56.0% to 60.0% and 66.0% to 70.0%,
the market win % buckets where a flat bet on every side made money.
Upcoming totals: bold 50.0% up to 60.0%.
Upcoming puck lines: bold 40.0% up to 45.0%, and 50.0% up to 60.0%.
Everything else is regular, including n/a. Each band includes its lower edge and excludes its
upper edge. The check reads the text shown in the table, so a cell that displays 60.0% is
never treated as 59.9%.
"""
from typing import Optional

BOLD = 'font-weight: 700;'
PLAIN = 'font-weight: 400;'

MARKET_BANDS = {
    'Total': ((50.0, 60.0),),
    'Puck line': ((40.0, 45.0), (50.0, 60.0)),
}
PROFITABLE_MARKET_BANDS = ((44.0, 48.0), (56.0, 60.0), (66.0, 70.0))


def parse_pct(text) -> Optional[float]:
    """'57.3%' -> 57.3 (percentage points); anything that is not a percent -> None."""
    try:
        return float(str(text).strip().rstrip('%'))
    except ValueError:
        return None


def is_bold_band(points: Optional[float]) -> bool:
    return points is not None and (55.0 <= points < 60.0 or points >= 65.0)


def in_bands(points: Optional[float], bands) -> bool:
    return points is not None and any(low <= points < high for low, high in bands)


def bold_model_win(df, column: str = 'Model win %', market_column: str = 'Market win %'):
    """Return a Styler that bolds the banded cells of `column`, and of the market win % column when
    it is present; the frame itself is unchanged."""
    if column not in df.columns:
        return df

    def style(col):
        return [BOLD if is_bold_band(parse_pct(v)) else PLAIN for v in col]

    def style_market(col):
        return [BOLD if in_bands(parse_pct(v), PROFITABLE_MARKET_BANDS) else PLAIN for v in col]

    styler = df.style.apply(style, subset=[column])
    if market_column in df.columns:
        styler = styler.apply(style_market, subset=[market_column])
    return styler


def bold_model_win_by_market(df, column: str = 'Model win %', market_column: str = 'Market', bands=None):
    """Like bold_model_win, but each row uses the bands for its own market (Total or Puck line)."""
    bands = MARKET_BANDS if bands is None else bands
    if column not in df.columns or market_column not in df.columns:
        return df
    markets = df[market_column].tolist()

    def style(col):
        return [BOLD if in_bands(parse_pct(v), bands.get(m, ())) else PLAIN for v, m in zip(col, markets)]

    return df.style.apply(style, subset=[column])
