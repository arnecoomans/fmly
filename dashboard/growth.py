"""
The archive over the years (#484): how many items, people and events it
held, and how many were added when - as this viewer may see them, counted
the way the dashboard's *numbers* block counts (counted(), shared with
blocks.numbers: the chart's last point is the tile).

A period - everything, or a stretch from the address (?from=2023-12&to=2024-01)
- is shown in steps that follow its length (step_for): months over two
years, weeks down to three months, days below that. One count query per
kind and period, by date_created; the totals before it in one more. Drawn
on the server as an SVG (chart()): no chart library, nothing external.

Counted from what's in the archive today, by when it was added: something
deleted since is missing from earlier periods too.
"""

from collections import namedtuple
from datetime import date, timedelta

from django.db.models import Count, DateField, Min
from django.db.models.functions import Trunc
from django.utils import timezone
from django.utils.dateformat import format as date_format
from django.utils.translation import gettext_lazy as _

from cmnsd.models.access import filter_accessible

# FMLY 3.0's soft launch - marked on the chart, and a preset.
LAUNCH = date(2026, 10, 6)

# The kinds counted: key, label, colour (the validated categorical order,
# the dataviz reference palette: blue, orange, aqua, yellow).
Series = namedtuple('Series', 'key label colour')
SERIES = (
  Series('content', _("items"), '#2a78d6'),
  Series('people', _("people"), '#eb6834'),
  Series('events', _("events"), '#1baf7a'),
  Series('transcripts', _("transcripts"), '#eda100'),
)

MONTH, WEEK, DAY = 'month', 'week', 'day'

# Where each kind's list is, for "what was added then" (core/filters/added.py):
# events on their overview with every kind, not only historical ones.
# Transcripts have no list of their own: no link.
LISTS = {'content': ('content:list', {}), 'people': ('people:person_list', {}), 'events': ('events:list', {'kind': 'all'})}

# The view by kind of item (?by=kind): five groups - photos and artworks
# apart, the rare kinds as one, so a new kind can't add a sixth line. Kind came with FMLY 3.0 but was filled in for every older
# item: the same timeline as the archive.
KIND = 'kind'
KIND_GROUPS = (
  ('documents', _("documents"), ('document',)),
  ('photos', _("photos"), ('photo',)),
  ('artworks', _("artworks"), ('artwork',)),
  ('books', _("books"), ('book',)),
  ('other', _("other items"), None),          # everything else: recordings, objects, unknown
)
KIND_SERIES = tuple(
  Series(key, label, colour) for (key, label, _kinds), colour in zip(KIND_GROUPS, ('#2a78d6', '#eb6834', '#9a4fb8', '#1baf7a', '#eda100'))
)

# The view by kind of event (?by=events): the same five-line limit - births,
# deaths and marriages as on the view by date, history apart (added on its
# own: no people), the rest as one.
EVENTS = 'events'
EVENT_GROUPS = (
  ('births', _("births"), ('birth',)),
  ('deaths', _("deaths"), ('death',)),
  ('marriages', _("marriages"), ('marriage',)),
  ('history', _("history"), ('historical',)),
  ('other', _("other events"), None),         # everything else: baptism, education, residence, migration, career, engagement, divorce
)
EVENT_SERIES = tuple(
  Series(key, label, colour) for (key, label, _kinds), colour in zip(EVENT_GROUPS, ('#2a78d6', '#eb6834', '#1baf7a', '#9a4fb8', '#eda100'))
)

# Per grouped view: its groups, its series, what it splits (a counted()
# key) and that list's own "all" (the events list shows history alone
# without ?kind=).
GROUPINGS = {
  KIND: (KIND_GROUPS, KIND_SERIES, 'content', {}),
  EVENTS: (EVENT_GROUPS, EVENT_SERIES, 'events', {'kind': 'all'}),
}


def added_links(start, last, by=None):
  """{key: address} - each kind's list, narrowed to what was added from
  start up to and including last. By kind (of item or event): the list of
  the period with that kind's button pressed (?kind= - the list's own, in
  the browser: the other kinds stay a click away); a group of several (or
  the rest), all of the period."""
  from django.urls import reverse
  from core.filters.added import added_url
  until = last + timedelta(days=1)
  if by in GROUPINGS:
    groups, _series, source, every = GROUPINGS[by]
    name = LISTS[source][0]
    return {
      key: added_url(reverse(name), start, until, **({'kind': kinds[0]} if kinds and len(kinds) == 1 else every))
      for key, _label, kinds in groups
    }
  return {key: added_url(reverse(name), start, until, **extra) for key, (name, extra) in LISTS.items()}


def counted(request):
  """{key: queryset} - what the numbers block and this page count, as far
  as this viewer may see it. People: family only (outsiders and possibly
  family came with FMLY3 - family only is one line from the start). Items:
  listable - a document with its pages once. Transcripts: of every item
  this viewer may see, pages too (they start with FMLY3: before it, a
  transcript was a description). Each a plain filter on pk:
  the visibility filters can be distinct(), which would merge records
  with the same timestamp when grouped."""
  from content.models import Content, Transcript
  from events.models import Event
  from people.models import Person
  querysets = {
    'content': Content.objects.visible_to(request).listable(),
    'people': filter_accessible(Person.objects.filter(family_connection=Person.FamilyConnection.FAMILY), request),
    'events': filter_accessible(Event.objects.all(), request),
    # A transcript is as visible as its item - a page's too, so not listable().
    'transcripts': Transcript.objects.filter(content__in=Content.objects.visible_to(request).values('pk')),
  }
  return {key: qs.model.objects.filter(pk__in=qs.values('pk')) for key, qs in querysets.items()}


def counted_by_kind(request, by=KIND):
  """{group: queryset} - the items (by=KIND) or events (by=EVENTS)
  counted (as counted()'s), by kind group."""
  groups, _series, source, _every = GROUPINGS[by]
  records = counted(request)[source]
  known = [kind for _key, _label, kinds in groups if kinds for kind in kinds]
  return {
    key: records.filter(kind__in=kinds) if kinds else records.exclude(kind__in=known)
    for key, _label, kinds in groups
  }


def step_for(start, end):
  """Months over two years, weeks from three months, else days."""
  days = (end - start).days
  if days > 730:
    return MONTH
  if days >= 90:
    return WEEK
  return DAY


def period_start(day, step):
  if step == MONTH:
    return day.replace(day=1)
  if step == WEEK:
    return day - timedelta(days=day.weekday())
  return day


def next_period(day, step):
  if step == MONTH:
    return (day.replace(day=28) + timedelta(days=4)).replace(day=1)
  return day + timedelta(days=7 if step == WEEK else 1)


def parse_bound(value, end=False):
  """'2023-12' (a month) or '2023-12-04' (a day) - for an end, a month
  means its last day. None if it isn't one."""
  try:
    parts = [int(part) for part in (value or '').split('-')]
    if len(parts) == 2:
      day = date(parts[0], parts[1], 1)
      return next_period(day, MONTH) - timedelta(days=1) if end else day
    if len(parts) == 3:
      return date(*parts)
  except (ValueError, TypeError):
    pass
  return None


def first_day(querysets):
  """The day the oldest counted record was added - None for an empty archive."""
  firsts = [qs.aggregate(first=Min('date_created'))['first'] for qs in querysets.values()]
  firsts = [timezone.localtime(first).date() for first in firsts if first]
  return min(firsts) if firsts else None


Period = namedtuple('Period', 'start end added totals')


def growth(request, start=None, end=None, today=None, by=None):
  """{'start', 'end', 'step', 'periods', 'series', 'first', 'by'} for
  start..end (both days; None: from the first record, up to today) - each
  period with what was added per kind and the totals at its end. by=KIND:
  the items by kind group; by=EVENTS the events. None when nothing is
  counted yet."""
  today = today or timezone.localdate()
  querysets = counted_by_kind(request, by) if by in GROUPINGS else counted(request)
  first = first_day(querysets)
  if first is None:
    return None
  start = max(start or first, first)
  end = min(end or today, today)
  if end < start:
    start, end = end, start
  step = step_for(start, end)
  start = period_start(start, step)
  periods = []
  day = start
  while day <= end:
    following = next_period(day, step)
    periods.append((day, following - timedelta(days=1)))
    day = following
  shown_end = end                   # the last period may run past today
  end = periods[-1][1]
  added = {}
  totals = {}
  for key, qs in querysets.items():
    totals[key] = qs.filter(date_created__date__lt=start).count()
    rows = (
      qs.filter(date_created__date__gte=start, date_created__date__lte=end)
      .annotate(period=Trunc('date_created', step, output_field=DateField()))
      .values('period').annotate(n=Count('pk')).values_list('period', 'n')
    )
    added[key] = dict(rows)
  result = []
  for period_first, period_last in periods:
    row = {key: added[key].get(period_first, 0) for key in querysets}
    for key in querysets:
      totals[key] += row[key]
    result.append(Period(period_first, period_last, row, dict(totals)))
  series = GROUPINGS[by][1] if by in GROUPINGS else SERIES
  return {'start': start, 'end': shown_end, 'step': step, 'periods': result, 'series': series, 'first': first, 'by': by}


def presets(first, today=None):
  """[(label, from, to)] - the stretches offered above the chart. from/to
  as in the address; '' for everything."""
  today = today or timezone.localdate()
  year_ago = period_start(today - timedelta(days=365), MONTH)
  recent = today - timedelta(days=59)                                       # 60 days, today included: by day
  offered = [(_("everything"), '', ''), (_("last 12 months"), year_ago.strftime('%Y-%m'), ''), (_("last 60 days"), recent.isoformat(), '')]
  if first and first < LAUNCH <= today:
    offered.append((_("since FMLY 3.0"), LAUNCH.isoformat(), ''))
  return offered


# The drawing ---------------------------------------------------------------

# Where everything goes: the page's chart (WIDE) and the square image to
# share (SQUARE: a header above the panels, a footer under them, bigger
# text - dashboard/growth_image.svg).
Layout = namedtuple('Layout', [
  'width', 'height',
  'left', 'right',               # the y-axis numbers; the line labels at the end
  'top', 'lines_height',         # the totals: a staircase per kind
  'gap', 'bars_height',          # added per period: stacked bars
  'axis',                        # the time labels, below the bars
  'label_space',                 # the line labels at least this far apart
  'time_label_space',            # the time labels at least this far apart
])
WIDE = Layout(960, None, 44, 150, 24, 260, 36, 110, 28, 16, 48)
SQUARE = Layout(1080, 1080, 72, 310, 250, 460, 76, 170, 46, 28, 84)
# One panel on its own, square (?panel=): the other gets no height - and
# the image template leaves it out.
SQUARE_TOTALS = Layout(1080, 1080, 72, 310, 250, 690, 0, 0, 46, 28, 84)
SQUARE_ADDED = Layout(1080, 1080, 72, 40, 250, 0, 0, 690, 46, 28, 84)
PANELS = {'totals': SQUARE_TOTALS, 'added': SQUARE_ADDED}


def nice_max(value):
  """A round top for an axis: 1, 2, 2.5 or 5 times a power of ten."""
  if value <= 0:
    return 1
  power = 1
  while power * 10 <= value:
    power *= 10
  for factor in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
    if factor * power >= value:
      return int(factor * power)
  return 10 * power


def ticks(top, count=4):
  """Round values from 0 to top; fewer when top doesn't divide (top 15: 0, 5, 10, 15)."""
  for parts in (count, 3, 2, 1):
    if top % parts == 0:
      return [top * i // parts for i in range(parts + 1)]
  return [0, top]


def spread(positions, space, low, high):
  """Nudge sorted label positions at least `space` apart, within low..high."""
  placed = []
  for position in sorted(positions):
    placed.append(max(position, placed[-1] + space) if placed else max(position, low))
  overflow = placed[-1] - high if placed else 0
  if overflow > 0:
    placed = [p - overflow for p in placed]
    for i in range(len(placed) - 2, -1, -1):
      placed[i] = min(placed[i], placed[i + 1] - space)
  return placed


def period_label(period, step, full=False):
  """'okt 2026', 'week of 5 okt 2026', '6 okt 2026' - in the viewer's language."""
  if step == MONTH:
    return date_format(period.start, 'F Y')
  if step == WEEK:
    return _("week of %(day)s") % {'day': date_format(period.start, 'j F Y')}
  return date_format(period.start, 'l j F Y' if full else 'j F Y')


def time_labels(periods, step, layout=WIDE):
  """[(index, text)] under the bars: a year at each January (months), a
  month at its first week (weeks), a day each Monday (days) - thinned out
  so they don't crowd."""
  labels = []
  for i, period in enumerate(periods):
    day = period.start
    if step == MONTH and (day.month == 1 or i == 0):
      labels.append((i, date_format(day, 'Y')))
    elif step == WEEK and (i == 0 or day.month != periods[i - 1].start.month):
      labels.append((i, date_format(day, 'b Y' if i == 0 or day.month == 1 else 'b')))
    elif step == DAY and (i == 0 or day.weekday() == 0):
      labels.append((i, date_format(day, 'j b')))
  room = (layout.width - layout.left - layout.right) / max(len(periods), 1)
  every = 1
  while len(labels) > 1 and every * room * min(
    (b[0] - a[0] for a, b in zip(labels, labels[1:])), default=1,
  ) < layout.time_label_space:
    every += 1
  return labels[::every]


def coord(value):
  """A coordinate as the SVG wants it: a point, never the viewer's decimal
  comma (a float in a template is localized - 12,5 in Dutch)."""
  return f'{value:.1f}'


def chart(data, zoom_url=None, layout=WIDE):
  """The geometry of the SVG for growth()'s data: the totals as a
  staircase per kind, what was added as stacked bars - each period a link
  to zoom in (zoom_url(period) - None for a day, or no zoom_url), with its
  numbers on hover. Templates: dashboard/_growth_chart.html (WIDE),
  dashboard/growth_image.svg (SQUARE)."""
  periods, step, series = data['periods'], data['step'], data['series']
  WIDTH, LEFT, RIGHT, TOP = layout.width, layout.left, layout.right, layout.top
  LINES_HEIGHT, GAP, BARS_HEIGHT = layout.lines_height, layout.gap, layout.bars_height
  HEIGHT = layout.height or TOP + LINES_HEIGHT + GAP + BARS_HEIGHT + layout.axis
  count = len(periods)
  plot = WIDTH - LEFT - RIGHT
  slot = plot / count

  def x(i):
    return LEFT + i * slot

  # Totals.
  top_total = nice_max(max((max(p.totals.values()) for p in periods), default=0))
  def y_total(value):
    return TOP + LINES_HEIGHT - value / top_total * LINES_HEIGHT
  base = {s.key: periods[0].totals[s.key] - periods[0].added[s.key] for s in series}
  lines = []
  for s in series:
    # No line along zero while there's nothing yet: a kind starts where
    # its first record came in (events, transcripts) - rising from zero
    # there, so that first step shows too.
    path = [f'M{x(0):.1f},{y_total(base[s.key]):.1f}'] if base[s.key] else []
    for i, period in enumerate(periods):
      total = period.totals[s.key]
      if not path:
        if not total:
          continue
        path.append(f'M{x(i):.1f},{y_total(0):.1f}')
      path.append(f'V{y_total(total):.1f}H{x(i + 1):.1f}')
    if path:
      lines.append({'series': s, 'path': ''.join(path), 'total': periods[-1].totals[s.key], 'y': y_total(periods[-1].totals[s.key])})
  for line, label_y in zip(
    sorted(lines, key=lambda line: line['y']),
    spread(sorted(line['y'] for line in lines), layout.label_space, TOP + 4, TOP + LINES_HEIGHT),
  ):
    line['label_y'] = coord(label_y)
  for line in lines:
    line['y'] = coord(line['y'])

  # Added per period.
  bars_top = TOP + LINES_HEIGHT + GAP
  top_added = nice_max(max((sum(p.added.values()) for p in periods), default=0))
  scale = BARS_HEIGHT / top_added
  added_sums = [{'series': s, 'total': sum(p.added[s.key] for p in periods)} for s in series]
  width = max(slot - 2, 1)          # a 2px gap between neighbours
  columns = []
  for i, period in enumerate(periods):
    segments, floor = [], bars_top + BARS_HEIGHT
    for s in series:
      n = period.added[s.key]
      if n:
        h = n * scale
        floor -= h
        segments.append({'series': s, 'y': coord(floor), 'height': coord(max(h - (1 if segments else 0), 1))})
    columns.append({
      'x': coord(x(i)), 'bar_x': coord(x(i) + (slot - width) / 2), 'width': coord(width),
      'segments': segments, 'period': period,
      'label': period_label(period, step, full=True),
      'url': zoom_url(period) if zoom_url and step != DAY else None,
    })

  launch = None
  if periods[0].start <= LAUNCH <= periods[-1].end:
    i = next(i for i, p in enumerate(periods) if p.start <= LAUNCH <= p.end)
    launch = {'x': coord(x(i)), 'label_x': coord(x(i) + layout.label_space // 4)}

  # Every number the template writes into the SVG: a string (coord), or an int.
  return {
    'width': WIDTH, 'height': HEIGHT, 'left': LEFT, 'tick_x': LEFT - round(layout.label_space * 0.4),
    'right_edge': WIDTH - RIGHT, 'label_x': WIDTH - RIGHT + round(layout.label_space * 0.6),
    'lines': lines, 'columns': columns, 'slot': coord(slot),
    'added_sums': [a for a in added_sums if a['total']],   # the legend of the bars on their own
    'total_ticks': [{'value': v, 'y': coord(y_total(v))} for v in ticks(top_total)],
    'added_ticks': [{'value': v, 'y': coord(bars_top + BARS_HEIGHT - v * scale)} for v in ticks(top_added, 4 if BARS_HEIGHT > 300 else 2)],
    'lines_top': TOP, 'panel_label_y': TOP - round(layout.label_space * 0.75), 'added_label_y': bars_top - round(layout.label_space * 0.75),
    'hit_height': LINES_HEIGHT + GAP + BARS_HEIGHT,
    'bars_bottom': bars_top + BARS_HEIGHT,
    'launch_label_y': TOP + round(layout.label_space * 0.65),
    'time_labels': [{'x': coord(x(i) + slot / 2), 'text': text} for i, text in time_labels(periods, step, layout)],
    'axis_y': bars_top + BARS_HEIGHT + round(layout.axis * 0.65),
    'footer_right': WIDTH - LEFT, 'footer_y': HEIGHT - 40,
    'launch': launch,
  }


# The view by date (?by=date): not when things were added, but the years
# they're about - items by their own date, events by when they happened,
# per decade: what's known of each stretch of the family's past, and where
# the events have little behind them. Books are left out: a book's date is
# when it was published - what someone read, not the family's history.
DATE = 'date'
DATED_ITEMS = (
  Series('documents', _("documents"), '#2a78d6'),
  Series('photos', _("photos"), '#eb6834'),
  Series('artworks', _("artworks"), '#9a4fb8'),
  Series('other', _("other items"), '#eda100'),
)
DATED_ITEM_KINDS = {'documents': ('document',), 'photos': ('photo',), 'artworks': ('artwork',)}
DATED_EVENTS = (
  Series('births', _("births"), '#2a78d6'),
  Series('deaths', _("deaths"), '#eb6834'),
  Series('marriages', _("marriages"), '#1baf7a'),
  Series('other', _("other events"), '#eda100'),
)
DATED_EVENT_KINDS = {'births': ('birth',), 'deaths': ('death',), 'marriages': ('marriage',)}

DATED_ALIVE = (Series('alive', _("family members alive"), '#eb6834'),)   # people's colour, as on the growth chart

Decade = namedtuple('Decade', 'start items events alive')

# Without a death, someone born longer ago than this is taken to have
# lived this long - not to today (born over a hundred years ago without a
# death is a loose end of its own).
LIFESPAN = 100


def alive_per_decade(people, events, today=None):
  """({decade: how many of `people` were alive in it}, how many have no
  birth year). Alive from the birth year up to and including the death
  year; without a death, to today - or LIFESPAN years, born longer ago;
  dead without a year: as far as known, up to their last dated event (a
  marriage, a move) or their birth. Births and deaths from `events`: what
  this viewer may see."""
  from collections import Counter
  year_now = (today or timezone.localdate()).year
  ids = set(people.values_list('pk', flat=True))
  mine = events.filter(people__in=ids)
  born, died, dead, last = {}, {}, set(), {}
  for pk, kind, year in mine.filter(kind__in=('birth', 'death')).values_list('people', 'kind', 'year'):
    if pk not in ids:
      continue
    if kind == 'birth' and year:
      born[pk] = year
    elif kind == 'death':
      dead.add(pk)
      if year:
        died[pk] = year
  for pk, year in mine.exclude(year=None).values_list('people', 'year'):
    if pk in ids:
      last[pk] = max(year, last.get(pk, year))
  alive = Counter()
  for pk, birth in born.items():
    if pk in died:
      end = died[pk]
    elif pk in dead:
      end = max(last.get(pk, birth), birth)
    else:
      end = min(year_now, birth + LIFESPAN)
    for decade in range(birth // 10 * 10, max(end, birth) // 10 * 10 + 1, 10):
      alive[decade] += 1
  return alive, len(ids) - len(born)


def _group(kind, kinds):
  """The group a kind counts in - 'other' for any not named."""
  return next((key for key, named in kinds.items() if kind in named), 'other')


def by_date(request):
  """Items (not books) and events this viewer may see, per decade of their
  own year - from the first decade with either to the last (`decades`,
  for the table); how many have no year, and how many books were left out.
  The chart (`shown`) starts at the first dated item: a few events reach
  centuries further back (a line of descent), which would squeeze the rest
  - counted in `earlier`. None when nothing is dated."""
  from collections import defaultdict
  querysets = counted(request)
  items = querysets['content'].exclude(kind='book')
  events = querysets['events']
  counts = {'items': defaultdict(lambda: dict.fromkeys((s.key for s in DATED_ITEMS), 0)),
            'events': defaultdict(lambda: dict.fromkeys((s.key for s in DATED_EVENTS), 0))}
  for name, queryset, kinds in (('items', items, DATED_ITEM_KINDS), ('events', events, DATED_EVENT_KINDS)):
    for year, kind, n in queryset.exclude(year=None).values_list('year', 'kind').annotate(n=Count('pk')).order_by():
      counts[name][year // 10 * 10][_group(kind, kinds)] += n
  alive, unborn = alive_per_decade(querysets['people'], events)
  dated = set(counts['items']) | set(counts['events']) | set(alive)
  if not dated:
    return None
  begin = min(counts['items']) if counts['items'] else min(dated)   # before the lookups below fill in every decade
  decades = [
    Decade(start, counts['items'][start], counts['events'][start], {'alive': alive.get(start, 0)})
    for start in range(min(dated), max(dated) + 1, 10)
  ]
  shown = [d for d in decades if d.start >= begin]
  earlier = [d for d in decades if d.start < begin]
  return {
    'decades': decades, 'shown': shown,
    'earlier': {'events': sum(sum(d.events.values()) for d in earlier), 'from': earlier[0].start if earlier else None},
    'first': shown[0].start, 'last': min(shown[-1].start + 9, timezone.localdate().year),
    'items': DATED_ITEMS, 'events': DATED_EVENTS, 'alive': DATED_ALIVE,
    'totals': {
      'items': {s.key: sum(d.items[s.key] for d in decades) for s in DATED_ITEMS},
      'events': {s.key: sum(d.events[s.key] for d in decades) for s in DATED_EVENTS},
      'alive': {'alive': max((d.alive['alive'] for d in decades), default=0)},   # the most at once, not a sum
    },
    'undated': {'items': items.filter(year=None).count(), 'events': events.filter(year=None).count(), 'people': unborn},
    'books': querysets['content'].filter(kind='book').count(),
  }


# height: None - as high as the panels need; a number - the image's (square).
DateLayout = namedtuple('DateLayout', 'width height left right top panel_height gap axis label_space')
DATE_WIDE = DateLayout(960, None, 44, 16, 24, 160, 44, 28, 44)
DATE_SQUARE = DateLayout(1080, 1080, 72, 40, 318, 166, 66, 46, 84)
DATE_SINGLE = DateLayout(1080, 1080, 72, 40, 250, 690, 0, 46, 84)   # one panel, square (?panel=)

# The panels of the view by date, in order - each also an image of its own.
DATE_PANELS = ('items', 'events', 'alive')


def decade_chart(data, layout=DATE_WIDE, only=None):
  """Three panels over one axis of decades: items, events, family alive -
  each a (stacked) bar per decade on a scale of its own; `only`: that one (the numbers differ; one
  scale per panel, never two on one). Coordinates as strings (coord)."""
  decades = data['shown']
  inner = layout.width - layout.left - layout.right
  slot = inner / len(decades)
  width = max(slot - 2, 1)
  panels = []
  top = layout.top
  for key in DATE_PANELS:
    if only and key != only:
      continue
    series = data[key]
    highest = nice_max(max(sum(getattr(d, key).values()) for d in decades))
    bottom = top + layout.panel_height
    scale = layout.panel_height / highest
    columns = []
    for i, decade in enumerate(decades):
      values = getattr(decade, key)
      base, segments = bottom, []
      for s in series:
        n = values[s.key]
        if n:
          height = n * scale
          segments.append({'series': s, 'y': coord(base - height), 'height': coord(height)})
          base -= height
      columns.append({'x': coord(layout.left + i * slot), 'bar_x': coord(layout.left + i * slot + (slot - width) / 2),
                      'decade': decade, 'values': values, 'total': sum(values.values()), 'segments': segments})
    panels.append({
      'key': key, 'series': series, 'columns': columns,
      'label_y': coord(top - 8), 'bottom': coord(bottom), 'top': coord(top),
      'ticks': [{'value': v, 'y': coord(bottom - v * scale)} for v in ticks(highest)],
      'totals': data['totals'][key],
    })
    top = bottom + layout.gap
  bottom = top - layout.gap
  # A year at each half century - every century when that crowds.
  every = 50
  while every / 10 * slot < layout.label_space:
    every *= 2
  labels = [{'x': coord(layout.left + i * slot + slot / 2), 'text': d.start}
            for i, d in enumerate(decades) if d.start % every == 0]
  return {
    'width': layout.width, 'height': layout.height or int(bottom + layout.axis + 4),
    'footer_right': layout.width - layout.left, 'footer_y': (layout.height or 0) - 40,
    'left': layout.left, 'right_edge': coord(layout.width - layout.right), 'tick_x': layout.left - 6,
    'slot': coord(slot), 'width_bar': coord(width), 'panels': panels, 'panel_height': layout.panel_height,
    'bars_bottom': coord(bottom), 'axis_y': coord(bottom + layout.axis - 8), 'time_labels': labels,
  }
