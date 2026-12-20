'''Do backup goalies explain model misses? Backfills starters from ESPN scoreboards, then groups scored games.

Analysis only. Nothing here changes the model or the recommendations.
'''
from collections import Counter
from datetime import date, timedelta
from typing import Callable, Dict, Iterable, List, Optional, Tuple

from src.utils.goalie_probables import parse_event

SITUATIONS = ('usual goalie both teams', 'home backup only', 'away backup only', 'both backups')
NO_DATA = 'no goalie data'
PAST_TTL = timedelta(days=30)
TODAY_TTL = timedelta(hours=1)


def scoreboard_url(client, game_date: str) -> str:
    return f'{client.ESPN_SCORES_API}?dates={game_date.replace("-", "")}'


def starters_for_dates(client, dates: Iterable[str]) -> Dict[str, dict]:
    '''Starting goalie names by ESPN event id, from each date's scoreboard. A failed date is skipped.'''
    found: Dict[str, dict] = {}
    today = date.today().isoformat()
    for day in sorted(set(dates)):
        ttl = PAST_TTL if day < today else TODAY_TTL
        try:
            data = client._fetch_sync(scoreboard_url(client, day), ttl=ttl)
        except Exception:
            continue
        for event in data.get('events', []):
            parsed = parse_event(event)
            if parsed and event.get('id') is not None:
                found[str(event['id'])] = {side: (parsed.get(side) or {}).get('name') for side in ('home', 'away')}
    return found


def attach_starters(records: List[dict], starters: Dict[str, dict]) -> Tuple[List[dict], int]:
    '''Copies of the records with home_starter and away_starter. The scoreboard wins over the logged
    pre-game goalie, because for finished games it lists who actually started.

    Returns the records and how many got both starters from the scoreboard. The pick log is never written.
    '''
    out, from_scoreboard = [], 0
    for record in records:
        found = starters.get(str(record.get('espn_game_id'))) or {}
        out.append(dict(
            record,
            home_starter=found.get('home') or record.get('home_goalie'),
            away_starter=found.get('away') or record.get('away_goalie'),
        ))
        if found.get('home') and found.get('away'):
            from_scoreboard += 1
    return out, from_scoreboard


def usual_goalies(records: List[dict]) -> Dict[str, str]:
    '''Each team's most frequent starter among these records.'''
    counts: Dict[str, Counter] = {}
    for record in records:
        for side in ('home', 'away'):
            name, team = record.get(f'{side}_starter'), record.get(f'{side}_team')
            if name and team:
                counts.setdefault(team, Counter())[name] += 1
    return {team: tally.most_common(1)[0][0] for team, tally in counts.items()}


def goalie_situation(record: dict, usual: Dict[str, str]) -> str:
    home, away = record.get('home_starter'), record.get('away_starter')
    if not home or not away:
        return NO_DATA
    home_backup = home != usual.get(record.get('home_team'))
    away_backup = away != usual.get(record.get('away_team'))
    if home_backup and away_backup:
        return SITUATIONS[3]
    if home_backup:
        return SITUATIONS[1]
    return SITUATIONS[2] if away_backup else SITUATIONS[0]


def backup_share(records: List[dict], usual: Dict[str, str]) -> Optional[float]:
    '''Share of team-games started by someone other than the team's usual goalie.'''
    total = backups = 0
    for record in records:
        for side in ('home', 'away'):
            name = record.get(f'{side}_starter')
            if name:
                total += 1
                backups += name != usual.get(record.get(f'{side}_team'))
    return backups / total if total else None
