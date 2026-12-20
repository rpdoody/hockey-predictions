'''Probable starting goalies from the ESPN scoreboard, for logging only.

Nothing here changes the model or the recommendations.
'''
from datetime import datetime, timedelta
from typing import Dict, Optional

_STATUS_KEYS = ('name', 'displayName', 'description', 'abbreviation', 'shortDetail', 'detail')


def _status_text(probable: dict) -> Optional[str]:
    '''Expected or Confirmed, however ESPN words it; None when no status text can be found.'''
    status = probable.get('status')
    candidates = [status] if isinstance(status, str) else []
    if isinstance(status, dict):
        candidates += [status.get(key) for key in _STATUS_KEYS]
        inner = status.get('type')
        if isinstance(inner, dict):
            candidates += [inner.get(key) for key in _STATUS_KEYS]
    candidates += [probable.get('statusText'), probable.get('statusDescription')]
    for value in candidates:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def parse_competitor(competitor: dict) -> dict:
    '''The probable goalie for one side of a scoreboard event, or an empty dict.'''
    for probable in competitor.get('probables') or []:
        if not isinstance(probable, dict):
            continue
        athlete = probable.get('athlete') or {}
        name = athlete.get('displayName') or athlete.get('fullName')
        if not name:
            continue
        status = _status_text(probable)
        athlete_id = athlete.get('id')
        return {
            'name': name,
            'id': None if athlete_id is None else str(athlete_id),
            'status': status,
            'raw': None if status else probable,
        }
    return {}


def parse_event(event: dict) -> Optional[dict]:
    competitors = ((event.get('competitions') or [{}])[0]).get('competitors') or []
    found = {}
    for competitor in competitors:
        side = competitor.get('homeAway')
        if side in ('home', 'away'):
            found[side] = parse_competitor(competitor)
    return found or None


def scoreboard_urls(client, days_ahead: int) -> list:
    '''The same scoreboard URLs the odds fetch uses, so the client cache answers them.'''
    now = datetime.now()
    return [f'{client.ESPN_SCORES_API}?dates={now + timedelta(days=i):%Y%m%d}' for i in range(days_ahead + 1)]


def probables_by_game(client, days_ahead: int) -> Dict[str, dict]:
    '''Probable goalies keyed by ESPN event id. Any fetch problem just leaves games out.'''
    found: Dict[str, dict] = {}
    for url in scoreboard_urls(client, days_ahead):
        try:
            data = client._fetch_sync(url)
        except Exception:
            continue
        for event in data.get('events', []):
            parsed = parse_event(event)
            if parsed and event.get('id') is not None:
                found[str(event['id'])] = parsed
    return found


def goalie_fields(probables: Optional[dict]) -> dict:
    '''Pick-log fields for one game. The raw entry is kept only when no status text was found.'''
    fields = {}
    for side in ('home', 'away'):
        info = (probables or {}).get(side) or {}
        fields[f'{side}_goalie'] = info.get('name')
        fields[f'{side}_goalie_id'] = info.get('id')
        fields[f'{side}_goalie_status'] = info.get('status')
        if info.get('raw') is not None:
            fields[f'{side}_goalie_raw'] = info['raw']
    return fields
