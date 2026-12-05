"""
"Added when": a list narrowed to what was added in a period - the links
from the archive over the years (dashboard/growth.py) to the items,
people and events behind a bar. The filter itself is cmnsd's range filter
on date_created (@api_model(filter_fields=['date_created']), cmnsd/api/
filtering.py): ?date_created__gte=2026-10-01&date_created__lt=2026-11-01 -
from a day, up to (not including) a day. This names the period for the
chip on the list, and makes the addresses.
"""

from datetime import date, timedelta
from urllib.parse import urlencode

from django.utils.dateformat import format as date_format
from django.utils.translation import gettext as _

FROM, UNTIL = 'date_created__gte', 'date_created__lt'


def added_params(start, until):
  """The query parameters for "added from start up to (not including) until"."""
  return {FROM: start.isoformat(), UNTIL: until.isoformat()}


def added_url(base, start, until, **extra):
  return f'{base}?{urlencode({**extra, **added_params(start, until)})}'


def _day(value):
  try:
    return date.fromisoformat((value or '')[:10])
  except ValueError:
    return None


def period_name(start, until):
  """'6 oktober 2026', 'oktober 2026', '6 – 12 oktober 2026',
  'since 6 oktober 2026' - in the viewer's language. until: the day after."""
  if start and until:
    last = until - timedelta(days=1)
    if last == start:
      return date_format(start, 'j F Y')
    if start.day == 1 and until.day == 1 and (until - start).days <= 31 and last.month == start.month:
      return date_format(start, 'F Y')
    if (start.year, start.month) == (last.year, last.month):
      return f"{date_format(start, 'j')} – {date_format(last, 'j F Y')}"
    return f"{date_format(start, 'j F Y')} – {date_format(last, 'j F Y')}"
  if start:
    return _("since %(day)s") % {'day': date_format(start, 'j F Y')}
  if until:
    return _("before %(day)s") % {'day': date_format(until, 'j F Y')}
  return ''


def added_filter(request):
  """For a list's chip: {'name', 'clear_url', 'params'} when the address
  narrows it to a period, else None. clear_url keeps the other parameters;
  params, for a search form to carry along."""
  start, until = _day(request.GET.get(FROM)), _day(request.GET.get(UNTIL))
  if not (start or until):
    return None
  rest = request.GET.copy()
  for key in (FROM, UNTIL):
    rest.pop(key, None)
  return {
    'name': period_name(start, until),
    'clear_url': f'?{rest.urlencode()}' if rest else request.path,
    'params': [(key, request.GET[key]) for key in (FROM, UNTIL) if request.GET.get(key)],
  }
