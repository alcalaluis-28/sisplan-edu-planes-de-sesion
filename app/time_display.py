"""Eventos UTC explícitos; la fecha de clase sin hora permanece intacta."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

LIMA = ZoneInfo('America/Lima')


def utc_iso(value):
    if value is None:
        return None
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def lima_text(value):
    instant = datetime.fromisoformat(utc_iso(value).replace('Z', '+00:00'))
    return instant.astimezone(LIMA).strftime('%d/%m/%Y %H:%M') + ' (hora de Lima)'


def school_year():
    return str(datetime.now(LIMA).year)
