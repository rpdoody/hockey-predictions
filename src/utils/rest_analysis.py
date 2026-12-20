'''Does rest explain model misses? Groups scored games by back-to-back status and rest gap.

Analysis only. Nothing here changes the model or the recommendations.
'''
import math
from datetime import date
from typing import Callable, Dict, List, Optional, Tuple

from src.utils.rest_days import rest_fields

REST_CAP = 4
SITUATIONS = ('neither back-to-back', 'home back-to-back only', 'away back-to-back only', 'both back-to-back')
GAPS = ('away 2+ days more rest', 'away 1 day more rest', 'equal rest', 'home 1 day more rest', 'home 2+ days more rest')


def rest_situation(record: dict) -> Optional[str]:
    home, away = record.get('home_back_to_back'), record.get('away_back_to_back')
    if home is None or away is None:
        return None
    if home and away:
        return SITUATIONS[3]
    if home:
        return SITUATIONS[1]
    return SITUATIONS[2] if away else SITUATIONS[0]


def rest_gap(record: dict) -> Optional[str]:
    home, away = record.get('home_rest_days'), record.get('away_rest_days')
    if home is None or away is None:
        return None
    gap = min(home, REST_CAP) - min(away, REST_CAP)
    if gap <= -2:
        return GAPS[0]
    if gap == -1:
        return GAPS[1]
    if gap == 0:
        return GAPS[2]
    return GAPS[3] if gap == 1 else GAPS[4]


def summarize(entries: List[dict]) -> dict:
    '''Model and market miss for the home side. A miss is home result minus predicted probability.'''
    rows = [e for e in entries if e.get('p_used') is not None and e.get('p_market') is not None]
    n = len(rows)
    if not n:
        return {'n': 0}
    model_miss = sum(e['home_won'] - e['p_used'] for e in rows)
    market_miss = sum(e['home_won'] - e['p_market'] for e in rows)
    variance = sum(e['p_used'] * (1 - e['p_used']) for e in rows)
    bets = [e['bet'] for e in rows if e.get('bet')]
    return {
        'n': n,
        'home_win_rate': sum(e['home_won'] for e in rows) / n,
        'avg_model': sum(e['p_used'] for e in rows) / n,
        'avg_market': sum(e['p_market'] for e in rows) / n,
        'model_miss': model_miss / n,
        'market_miss': market_miss / n,
        'z': model_miss / math.sqrt(variance) if variance else 0.0,
        'model_brier': sum((e['home_won'] - e['p_used']) ** 2 for e in rows) / n,
        'market_brier': sum((e['home_won'] - e['p_market']) ** 2 for e in rows) / n,
        'bets': len(bets),
        'units': sum(b['profit'] for b in bets),
    }


def group_entries(entries: List[dict], records_by_game: Dict[str, dict], label: Callable[[dict], Optional[str]]) -> Dict[str, List[dict]]:
    groups: Dict[str, List[dict]] = {}
    for entry in entries:
        record = records_by_game.get(entry.get('game_id'))
        name = label(record) if record else None
        groups.setdefault(name or 'no rest data', []).append(entry)
    return groups


def format_table(title: str, groups: Dict[str, List[dict]], order) -> List[str]:
    header = '{:<26}{:>5}{:>8}{:>8}{:>8}{:>9}{:>9}{:>6}{:>7}{:>8}'.format(
        '', 'n', 'home%', 'model', 'market', 'mdl miss', 'mkt miss', 'z', 'bets', 'units')
    lines = ['', title, header]
    for name in [*order, 'no rest data']:
        if name not in groups:
            continue
        s = summarize(groups[name])
        if not s['n']:
            continue
        lines.append('{:<26}{:>5}{:>8.1%}{:>8.1%}{:>8.1%}{:>+9.1%}{:>+9.1%}{:>6.1f}{:>7}{:>+8.2f}'.format(
            name, s['n'], s['home_win_rate'], s['avg_model'], s['avg_market'],
            s['model_miss'], s['market_miss'], s['z'], s['bets'], s['units']))
    return lines


def season_for_date(game_date) -> Optional[str]:
    '''NHL season id (such as 20262027) a game date falls in, or None if the date cannot be read.'''
    try:
        day = date.fromisoformat(str(game_date)[:10])
    except ValueError:
        return None
    start = day.year if day.month >= 8 else day.year - 1
    return f'{start}{start + 1}'


def fill_missing_rest(records: List[dict], dates_for: Callable[[str, str], list]) -> Tuple[List[dict], int]:
    '''Copies of the records with rest fields computed from team schedules wherever the log has none.

    Logged values are kept as they are, and the pick log itself is never written. Returns the records
    and how many now have rest data for both teams that did not before.
    '''
    filled, added = [], 0
    for record in records:
        season = season_for_date(record.get('game_date'))
        missing = [side for side in ('home', 'away') if record.get(f'{side}_rest_days') is None]
        if not missing or season is None:
            filled.append(record)
            continue
        updated = dict(record)
        for side in missing:
            updated.update(rest_fields(record['game_date'], dates_for(record.get(f'{side}_team'), season), side))
        filled.append(updated)
        if updated.get('home_rest_days') is not None and updated.get('away_rest_days') is not None:
            added += 1
    return filled, added
