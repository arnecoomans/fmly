"""
What the dashboard shows - one function per block, each only what the
viewer may see (status + visibility, cmnsd filter_accessible; an event
through its people). The reading blocks are for everyone; the work blocks
(inbox, notes, loose ends) only for someone who edits.
"""

from datetime import date, timedelta

from django.db import models
from django.utils.translation import gettext_lazy as _

from cmnsd.models.access import filter_accessible

# The dashboard's anniversaries: a teaser to the archive - the milestones of
# a life and history. A migration, a career step, an engagement matter once
# someone interests you: on their page and in the calendar, not here.
ANNIVERSARY_KINDS = ('birth', 'death', 'marriage', 'historical')


def on_this_day(request, today=None):
  """(today's, the coming week's): what happened on today's date across
  the years, and on the seven days after it - the week always, so the
  block doesn't change shape from one day to the next; today's above it
  when there are any. Births, deaths, marriages and history only
  (ANNIVERSARY_KINDS); the rest of the rules are events/anniversaries.py's."""
  from events.anniversaries import anniversaries
  today = today or date.today()
  return (
    anniversaries(request, days=[today], kinds=ANNIVERSARY_KINDS),
    anniversaries(request, days=[today + timedelta(days=n) for n in range(1, 8)], kinds=ANNIVERSARY_KINDS),
  )


def recently_added(request, count=10):
  """The newest published items (wholes) this viewer may see - ten: two
  rows of five, or of four (the last two hidden) on a narrower block."""
  from content.models import Content
  return list(
    Content.objects.visible_to(request).listable().filter(status=Content.Status.PUBLISHED)
    .select_related('photo_detail', 'document_detail').order_by('-date_created')[:count]
  )


def open_to_everyone(request, count=4):
  """Signed out: what of the archive is open to everyone, as a hint under
  the welcome - how many people and items a visitor may see (the People
  list counted over every group: what's public may be only possibly
  family), and the newest items, as cards. None when nothing is."""
  from cmnsd.api.filtering import visible_queryset
  from cmnsd.api.registry import API_REGISTRY
  from content.models import Content
  from people.models import Person
  people = visible_queryset(Person, API_REGISTRY[Person], request).count()
  content = Content.objects.visible_to(request).listable().filter(status=Content.Status.PUBLISHED).count()
  if not people and not content:
    return None
  return {'people': people, 'content': content, 'items': recently_added(request, count) if content else []}


def family_favorites(request, count=10):
  """What stands out: the items with the most favorites (core/favorites.py)
  - ten, as recently added."""
  from core.favorites import family_favorites as favorites
  return favorites(request, count)


def conversation(request, count=3):
  """The latest comments this viewer may see (core/comments.py)."""
  if not request.user.is_authenticated:
    return []
  from core.comments import visible_comment_feed
  return list(visible_comment_feed(request)[:count])


def from_the_archive(request):
  """One image at random, from what this viewer may see."""
  from content.models import Content
  items = Content.objects.visible_to(request).listable().filter(status=Content.Status.PUBLISHED, kind__in=Content.PICTURES).exclude(file='')
  return items.order_by('?').first()


def numbers(request):
  """The archive in numbers - each as far as this viewer may see it: the
  things in it (people, items, events, places) and what's said and found
  about them (comments, notes, tags). People: family only, as the People
  list it links to shows by default - outsiders (authors, neighbours) and
  possibly family are in the archive for another reason."""
  from core.comments import visible_comment_feed
  from core.models import Tag
  from notes.models import Note
  from places.models import Place
  from .growth import counted
  archive = counted(request)   # the same as the archive over the years counts
  return {
    'people': archive['people'].count(),
    'content': archive['content'].count(),
    'events': archive['events'].count(),
    'places': Place.objects.count(),
    'comments': visible_comment_feed(request).count(),
    'notes': filter_accessible(Note.objects.all(), request).count(),
    'tags': filter_accessible(Tag.objects.all(), request).count(),
  }


def your_work(request):
  """For someone who edits: the inbox, their open notes."""
  from content.views.upload import inbox_items
  from notes.models import Note
  user = request.user
  if not user.is_authenticated:
    return None
  work = {}
  if user.has_perm('content.add_content'):
    from content.views.upload import inbox_total
    drafts = inbox_items(user)
    work['inbox'] = {'count': inbox_total(user), 'latest': latest_draft_groups(drafts)}
  if user.has_perm('notes.add_note'):
    work['notes'] = list(Note.objects.visible_to(request).filter(user=user, kind__in=(Note.Kind.TODO, Note.Kind.QUESTION)).in_order()[:5])
  return work or None


# Loose ends: what's missing, each a filtered list (dashboard/loose-ends/<name>/).
# In the order of the dashboard: first high impact - what makes the
# archive more useful or more right when done: documented events, people
# with their facts and on their pictures - then low impact (LOW_IMPACT),
# each group most pressing first.
LOOSE_ENDS = {
  # High impact.
  'wider-comments': _("comments wider than their item"),
  'marked': _("marked as a loose end"),
  'other-events': _("events of kind 'other' - does a kind fit?"),
  'people-without-role': _("people on items without a role"),
  'undocumented-events': _("events without documentation"),   # documented events make the content useful
  'undated-events': _("events without a date"),
  'no-birth': _("people without a birth"),
  'no-death': _("people born over 100 years ago without a death"),
  'photos-without-people': _("pictures without people"),   # photos and artworks (Content.PICTURES); the name stays - dismissals and addresses use it
  # Low impact.
  'no-parents': _("people without parents"),
  'colonial-place-names': _("colonial place names after independence"),
  'no-source': _("published documents without a source"),
  'no-transcript': _("documents without a transcript"),
  'open-transcripts': _("transcripts to finish or check"),
  'lone-places': _("places on their own (no parent, nothing under them)"),
  'low-resolution': _("images in low resolution"),
}
# Worth doing, little missed when they stay: a better scan, a family further
# back, a transcript - a group of their own below the high-impact ones.
LOW_IMPACT = ('no-parents', 'colonial-place-names', 'no-source', 'no-transcript', 'open-transcripts', 'lone-places', 'low-resolution')

# Document kinds whose value is a few facts, not their text: an identity
# document - a passport application, an ID card - is a form; its people are
# tagged and its facts go to them (birth, profession). Not "without a
# transcript", and not counted in the documents bar (dashboard/progress.py).
NO_TRANSCRIPT_KINDS = ('identity',)

# Document kinds that were published: where they came from - which paper,
# which date, a Delpher link, which book - belongs in *source*; without it
# it was forgotten, almost always. Records from an archive (civil, service,
# war) aren't here: often the family's own copy.
SOURCE_KINDS = ('newspaper', 'advertisement', 'publication_excerpt')

# Below this many pixels an image is a loose end: a better scan or original
# is worth looking for. Total pixels, not the short side - a newspaper
# clipping is a narrow strip by nature. 0.5 MP is about 800 x 600.
LOW_RESOLUTION_PIXELS = 500_000


def marked_loose_ends(request):
  """What's tagged "Loose end" (core.tags.LOOSE_END_SLUG), as this viewer
  may see it: {'people', 'content', 'events', 'notes'}."""
  from content.models import Content
  from core.tags import loose_end_tag
  from events.models import Event
  from notes.models import Note
  from people.models import Person
  tag = loose_end_tag()
  if tag is None:
    return {'people': [], 'content': [], 'events': [], 'notes': []}
  return {
    'people': list(filter_accessible(Person.objects.filter(tags=tag), request)),
    'content': list(Content.objects.visible_to(request).filter(tags=tag)),
    'events': list(filter_accessible(Event.objects.filter(tags=tag).prefetch_related('people'), request)),
    'notes': list(Note.objects.visible_to(request).filter(tags=tag)),
  }


DISMISSABLE = lambda name: name in LOOSE_ENDS and name != 'marked'   # marked: remove the tag instead


def latest_draft_groups(drafts, limit=5):
  """The newest drafts, one per item: a draft page shows as its whole - as
  in the inbox (content.views.upload.inbox_rows), where they're published
  together. Each with `draft_pages`: how many of its pages are drafts."""
  shown, pages = [], {}
  for item in drafts.select_related('parent').order_by('-date_created', '-pk'):
    whole = item.parent if item.parent_id else item
    if whole.pk not in pages:
      if len(shown) == limit:
        continue
      pages[whole.pk] = 0
      shown.append(whole)
    if item.parent_id:
      pages[whole.pk] += 1
  for whole in shown:
    whole.draft_pages = pages[whole.pk]
  return shown


def family_names_first(people):
  """People born with one of the archive's family names (settings.FAMILIES,
  their last name at birth, any case) first, then the rest - each in
  Person's own order."""
  from django.conf import settings
  from django.db.models import BooleanField, Case, Q, Value, When
  from people.models import Person
  names = [name.strip() for name in getattr(settings, 'FAMILIES', []) if name.strip()]
  if not names:
    return people
  born = Q()
  for name in names:
    born |= Q(last_name__iexact=name)
  ranked = people.annotate(born_in_family=Case(When(born, then=Value(True)), default=Value(False), output_field=BooleanField()))
  return ranked.order_by('-born_in_family', *Person._meta.ordering)


def loose_end_items(name, request, dismissed=False):
  """The objects behind a loose end - only what this viewer may see, less
  those dismissed from it ("fine as it is", LooseEndDismissal); with
  dismissed=True only those. (The marked ones are of several kinds:
  marked_loose_ends - not dismissable: removing the tag is how.)"""
  items = _loose_end_queryset(name, request)
  if items is None:
    return None
  from django.contrib.contenttypes.models import ContentType
  from .models import LooseEndDismissal
  ids = LooseEndDismissal.objects.filter(name=name, content_type=ContentType.objects.get_for_model(items.model)).values('object_id')
  return items.filter(pk__in=ids) if dismissed else items.exclude(pk__in=ids)


def wider_comments(request):
  """Comments more visible than what they're on (issue #481): the item was
  made narrower after them. Not a leak - a comment shows only to who may see
  its item too - but was the item narrowed on purpose? Nothing changes by
  itself (a mistake would hide comments for good): staff restore the item,
  or narrow the comment, or leave it ("fine as it is").
  Not the other way: a comment narrower than its item is its author's
  choice - an aside - not something to review. Only on items with a
  visibility of their own (an event has none); not deleted ones; as this
  viewer may see them."""
  from django.contrib.contenttypes.models import ContentType
  from content.models import Content
  from core.models import Comment, VISIBILITY_ORDER
  from people.models import Person
  wider = models.Q(pk__in=[])
  for model in (Content, Person):
    kind = ContentType.objects.get_for_model(model)
    for index, level in enumerate(VISIBILITY_ORDER):
      wider |= models.Q(
        target_content_type=kind, target_id__in=model.objects.filter(visibility=level).values('pk'),
        visibility__in=VISIBILITY_ORDER[index + 1:],
      )
  comments = Comment.objects.exclude(status=Comment.Status.DELETED).filter(wider)
  return Comment.filter_own(comments, request).select_related('user').order_by('-date_created')


def role_items(request):
  """The items with someone on them this viewer may see - the whole of the
  "without a role" loose end (its bar, dashboard/progress.py)."""
  from content.models import Content
  from people.models import Person
  people = filter_accessible(Person.objects.all(), request)
  return Content.objects.visible_to(request).filter(person_links__person__in=people).distinct()


def published_documents(request):
  """Newspaper clippings, advertisements and publication excerpts
  (SOURCE_KINDS) this viewer may see - whole items: a part's source is its
  whole's."""
  from content.models import Content
  return Content.objects.visible_to(request).listable().filter(
    kind=Content.Kind.DOCUMENT, document_detail__document_kind__in=SOURCE_KINDS,
  )


def latest_date(event):
  """The latest day an event's date may mean - for "could it be after a
  cut-off?". A year alone: its last day; a month: its last day; before a
  year (or month): the day before it. Circa and after: as the date given -
  "after 1945" is from 1945 on, "after 1930" isn't asked about. None
  without a year."""
  import calendar
  if not event.year:
    return None
  if event.date_qualifier == 'before':
    first = date(event.year, event.month or 1, 1)
    return first - timedelta(days=1)
  if event.month and event.day:
    return date(event.year, event.month, min(event.day, calendar.monthrange(event.year, event.month)[1]))
  if event.month:
    return date(event.year, event.month, calendar.monthrange(event.year, event.month)[1])
  return date(event.year, 12, 31)


def colonial_place_events(events):
  """Events that may be after a colonial country stopped being one, with a
  place in it (issue #516): settings.COLONIAL_PLACE_NAMES maps a top-level
  place's name to the day its name no longer applied - Nederlands Indië
  from the proclamation, 17 August 1945. A place in the archive's voice,
  not the person's: their stance stays in the sources. A date that could
  be either side counts (a bare 1945): a loose end only asks to check."""
  from django.conf import settings
  from places.models import Place
  rules = {name: date.fromisoformat(day) for name, day in getattr(settings, 'COLONIAL_PLACE_NAMES', {}).items()}
  if not rules:
    return events.none()
  places = {place.pk: place for place in Place.objects.only('pk', 'name', 'parent_id')}

  def top(place):
    seen = set()
    while place.parent_id and place.parent_id in places and place.pk not in seen:
      seen.add(place.pk)
      place = places[place.parent_id]
    return place

  cutoff = {pk: rules[top(place).name] for pk, place in places.items() if top(place).name in rules}
  if not cutoff:
    return events.none()
  candidates = (
    events.filter(places__in=cutoff, year__gte=min(day.year for day in cutoff.values()))
    .distinct().prefetch_related('places')
  )
  found = [
    event.pk for event in candidates
    if any(place.pk in cutoff and latest_date(event) >= cutoff[place.pk] for place in event.places.all())
  ]
  return events.filter(pk__in=found).order_by('year', 'month', 'day', 'pk')


def _loose_end_queryset(name, request):
  """Each loose end's own rule, before dismissals."""
  from content.models import Content
  from events.models import Event
  from people.models import Person
  people = filter_accessible(Person.objects.all(), request)
  events = filter_accessible(Event.objects.all(), request)
  if name == 'no-birth':
    # Family and possibly family: an outsider (an author, a neighbour) is in
    # the archive for another reason - their birth isn't missing.
    return people.exclude(family_connection=Person.FamilyConnection.OUTSIDER).exclude(
      pk__in=Event.objects.current().filter(kind='birth').values('people'),
    )
  if name == 'no-death':
    # Born more than a century ago, no death on record - not even one
    # without a date ("died, details unknown"). Family and possibly family,
    # as no-birth; without a birth year there's nothing to go by.
    long_ago = Event.objects.current().filter(kind='birth', year__lte=date.today().year - 100).values('people')
    died = Event.objects.current().filter(kind='death').values('people')
    return people.exclude(family_connection=Person.FamilyConnection.OUTSIDER).filter(pk__in=long_ago).exclude(pk__in=died)
  if name == 'no-parents':
    # Born with one of the archive's own names (settings.FAMILIES) first:
    # their parents are the family's line; then the ones who married in.
    return family_names_first(people.exclude(relations_to__relation_type='parent').filter(family_connection='family'))
  if name == 'photos-without-people':
    return Content.objects.visible_to(request).listable().filter(kind__in=Content.PICTURES, people__isnull=True)
  if name == 'undocumented-events':
    # Not a source cited in the description either: those are documented,
    # outside the archive (cited_events, shown below the list).
    return unproven_events(request).exclude(description__iregex=SOURCE_CITED)
  if name == 'wider-comments':
    return wider_comments(request)
  if name == 'people-without-role':
    # An item with someone on it whose role isn't set (ContentPerson, issue
    # #471) - only people this viewer may see: they can't set the role of
    # someone hidden. Parts too: a person can be on a page. With the count.
    return role_items(request).filter(person_links__role='', person_links__person__in=people).select_related('photo_detail', 'document_detail').annotate(
      without_role=models.Count('person_links', filter=models.Q(person_links__role='', person_links__person__in=people), distinct=True),
    )
  if name == 'undated-events':
    return events.filter(year__isnull=True)
  if name == 'other-events':
    # A migration or residence entered as 'other' ("Aankomst per Sibajak"):
    # give it its kind - or "fine as it is" for what really is something else.
    return events.filter(kind='other')
  if name == 'lone-places':
    # Outside the place tree: a town that belongs under its country, or a
    # country with nothing under it yet ("fine as it is"). Places have no
    # visibility of their own - every editor sees them all.
    from places.models import Place
    return Place.objects.filter(parent__isnull=True, children__isnull=True).order_by('name')
  if name == 'low-resolution':
    # Smallest first (Content.width/height, as shown).
    return (
      Content.objects.visible_to(request).filter(width__isnull=False, height__isnull=False)
      .annotate(pixels=models.F('width') * models.F('height')).filter(pixels__lt=LOW_RESOLUTION_PIXELS)
      .order_by('pixels', 'name')
    )
  if name == 'no-transcript':
    # Scanned documents nobody transcribed yet - images only: the transcribe
    # page doesn't do PDF pages yet; not the kinds that need none
    # (NO_TRANSCRIPT_KINDS). Those from Delpher first - quick: its OCR is a
    # start - then newest first.
    from_delpher = models.Case(models.When(source__icontains='delpher.nl', then=models.Value(True)), default=models.Value(False), output_field=models.BooleanField())
    return (
      Content.objects.visible_to(request).listable()
      .filter(kind=Content.Kind.DOCUMENT, file__iregex=r'\.(jpe?g|png|gif|webp|tiff?)$', transcripts__isnull=True)
      .exclude(document_detail__document_kind__in=NO_TRANSCRIPT_KINDS)
      .annotate(from_delpher=from_delpher)
      .order_by('-from_delpher', '-date_created', '-pk')
    )
  if name == 'no-source':
    # Published, and nothing in *source* (spaces don't count). Newest first:
    # most likely what was just added.
    return (
      published_documents(request).filter(source__regex=r'^\s*$')
      .select_related('document_detail').order_by('-date_created', '-pk')
    )
  if name == 'colonial-place-names':
    # A colonial name used for a time it no longer applied (issue #516):
    # fix it on the event's page - the place under the later country - or
    # "fine as it is" for a deliberate exception. Oldest first.
    return colonial_place_events(events)
  if name == 'open-transcripts':
    # A transcript marked incomplete, or an automatic one nobody checked -
    # each item once, with why (open_incomplete / open_unchecked), oldest first.
    from content.models import Transcript
    mine = Transcript.objects.filter(content=models.OuterRef('pk'))
    incomplete = models.Exists(mine.filter(incomplete=True))
    unchecked = models.Exists(mine.filter(method=Transcript.Method.AUTOMATIC))
    return (
      Content.objects.visible_to(request)
      .annotate(open_incomplete=incomplete, open_unchecked=unchecked)
      .filter(models.Q(open_incomplete=True) | models.Q(open_unchecked=True))
      .order_by('date_created', 'pk')
    )
  return None


def documentable_events(events):
  """The events a document can prove: those with people, not history."""
  from events.models import Event
  return events.exclude(kind=Event.Kind.HISTORICAL).filter(people__isnull=False).distinct()


def unproven_events(request):
  """Events an item could prove (documentable_events) without one
  documenting it (the event page's "documented by") - as far as this
  viewer may see: what they can't see doesn't count, nor leak. Not
  history: its source goes in its description."""
  from content.models import Content
  from events.models import Event
  events = filter_accessible(Event.objects.all(), request)
  return documentable_events(events).exclude(content__in=Content.objects.visible_to(request)).distinct()


# A description that cites a source: a link, the word "bron" or "source"
# ("Bron: IGV: Kleian's adresboek 1917", "[bron](https://www.delpher.nl/...)"),
# or "Uit:" - documented, outside the archive: a whole adresboek is too much
# to store for this. Not a detail ("Nabij vliegveld Semarang") or a quoted
# line with no source named. For SQLite (Python re) and PostgreSQL alike:
# no \b.
SOURCE_CITED = r'https?://|(^|[^a-z0-9])(bron|bronnen|source|sources)([^a-z0-9]|$)|(^|[^a-z0-9])uit:'


def cited_events(request):
  """Events without an item documenting them, but with a source in their
  description (SOURCE_CITED) - the second part of "events without
  documentation": done, its source outside the archive. The event row
  shows the description, so what it cites shows with it."""
  return unproven_events(request).filter(description__iregex=SOURCE_CITED)


def events_by_person(events, request):
  """Events in one list, each person's together - their birth
  first, death last - people by name (as the people list), each event
  once (a marriage under the first of its people); events without people
  this viewer may see last."""
  from people.models import Person
  # Rendered as event rows (event/_event.html): places named in full, and
  # spouses' ages at a marriage - preloaded, not a query each.
  events = list(events.prefetch_related('people', 'places__parent__parent'))
  Person._attach_lifespan([p for event in events if event.kind == 'marriage' for p in event.people.all()])
  from core.tags import attach_event_tags
  attach_event_tags(events, request)
  visible = set(filter_accessible(Person.objects.all(), request).filter(
    pk__in=[p.pk for event in events for p in event.people.all()],
  ).values_list('pk', flat=True))
  life_order = {'birth': 0, 'death': 2}

  def name_key(person):
    return ((person.last_name or person.married_name or '').casefold(), (person.given_name or '').casefold(), person.pk)

  def first_person(event):
    shown = [p for p in event.people.all() if p.pk in visible]
    return min(shown, key=name_key) if shown else None

  def key(event):
    person = first_person(event)
    return (person is None, name_key(person) if person else ('', '', 0), life_order.get(event.kind, 1))

  return sorted(events, key=key)


def is_editor(user):
  """Someone who maintains the archive: loose ends are theirs to fix."""
  return bool(user and user.is_authenticated and (user.has_perm('people.change_person') or user.has_perm('content.change_content')))


def loose_ends(request):
  """[(name, label, count, bar)] for an editor - only the ones not empty;
  bar: its progress (dashboard/progress.py), or None."""
  if not is_editor(request.user):
    return []
  rows = []
  for name, label in LOOSE_ENDS.items():
    if name == 'marked':
      count = sum(len(objects) for objects in marked_loose_ends(request).values())
    else:
      count = loose_end_items(name, request).distinct().count()
    if count:
      rows.append((name, label, count))
  from .progress import attach
  return attach(rows, request)


def loose_end_groups(rows):
  """The dashboard's loose ends (loose_ends) in their two groups:
  [(key, label, rows)] - 'high', 'low' (folds on the dashboard) - only
  the ones not empty."""
  high = [row for row in rows if row[0] not in LOW_IMPACT]
  low = [row for row in rows if row[0] in LOW_IMPACT]
  return [group for group in (('high', _("high impact"), high), ('low', _("low impact"), low)) if group[2]]


def you(request):
  """The viewer's own record, when their account is linked to a person."""
  person = getattr(request.user, 'person', None) if request.user.is_authenticated else None
  if person is None:
    return None
  from content.models import Content
  return {'person': person, 'content': Content.objects.visible_to(request).filter(people=person).count()}
