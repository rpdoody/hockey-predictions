"""Bold the model win % cells that fall in the bands that have paid off historically.

Bold: 55.0% up to (not including) 60.0%, and 65.0% or higher.
Regular: everything else, including 50-55%, 60-65%, below 50% and n/a.
The check reads the text shown in the table, so a cell that displays 60.0% is never bold.
"""
from typing import Optional

BOLD = 'font-weight: 700;'
PLAIN = 'font-weight: 400;'


def parse_pct(text) -> Optional[float]:
    """'57.3%' -> 57.3 (percentage points); anything that is not a percent -> None."""
    try:
        return float(str(text).strip().rstrip('%'))
    except ValueError:
        return None


def is_bold_band(points: Optional[float]) -> bool:
    return points is not None and (55.0 <= points < 60.0 or points >= 65.0)


def bold_model_win(df, column: str = 'Model win %'):
    """Return a Styler that bolds the banded cells of `column`; the frame itself is unchanged."""
    if column not in df.columns:
        return df

    def style(col):
        return [BOLD if is_bold_band(parse_pct(v)) else PLAIN for v in col]

    return df.style.apply(style, subset=[column])
