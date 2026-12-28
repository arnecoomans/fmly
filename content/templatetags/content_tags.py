import os

from django import template

register = template.Library()


@register.filter
def visible_portrait(person, user):
  """{% with portrait=person|visible_portrait:request.user %} - the
  person's primary content.Portrait (photo + crop), only if this viewer may
  see both the person and the photo, and it's an image with a file.
  Otherwise None, and
  the avatar falls back to initials: a public person's family-only
  portrait must not show (or 404 as a broken image) for a signed-out
  visitor.

  A portrait taken from a document (e.g. a passport scan) is only used
  once its crop is set: the face is a small part of the page, and a
  center crop shows paper, not a person - worse than initials."""
  link = getattr(person, 'primary_portrait_link', None)
  if link is None:
    return None
  content = link.content
  if not content.file or content.media_type != 'image':
    return None
  if content.kind == content.Kind.DOCUMENT and link.crop_box is None:
    return None
  if not person.is_visible_to(user) or not content.is_accessible_to(user):
    return None
  return link


@register.filter
def portrait_to_crop(person, user):
  """{% if person|portrait_to_crop:request.user %} - the person's primary
  Portrait when this viewer may see both the person and the photo (an
  image), also when the avatar doesn't use it yet (a document portrait
  without a crop): edit mode's pencil, to crop it."""
  link = getattr(person, 'primary_portrait_link', None)
  if link is None or not link.content.file or link.content.media_type != 'image':
    return None
  if not person.is_visible_to(user) or not link.content.is_accessible_to(user):
    return None
  return link


# Bootstrap Icons per kind - the card's kind icon / icon chip.
_KIND_ICONS = {
  'photo': 'image',
  'artwork': 'palette',
  'document': 'file-earmark-text',
  'book': 'book',
  'object': 'gem',
  'recording': 'play-circle',
  'unknown': 'question-square',
}


@register.filter
def kind_icon(content):
  """{{ item|kind_icon }} -> a Bootstrap Icons name (without bi-). A PDF
  document gets the PDF icon; otherwise by kind."""
  if content.kind == 'document' and content.media_type == 'pdf':
    return 'file-earmark-pdf'
  return _KIND_ICONS.get(content.kind, 'file-earmark')


@register.filter
def partial_date(obj):
  """{{ item|partial_date }} -> '5-7-1968', 'ca. 1950', 'before 1950' or ''
  - PartialDateMixin.partial_date_display(): only the known parts, with
  the date qualifier."""
  display = getattr(obj, 'partial_date_display', None)
  return display() if display else ''


@register.filter
def date_sort_key(obj):
  """{{ item|date_sort_key }} -> '1943-05-00' - a text-sortable key from
  PartialDateMixin's year/month/day (unknown parts 00), '' when there's
  no year: for the "by date" sort (cmnsd.js sort.js puts '' last)."""
  if not getattr(obj, 'year', None):
    return ''
  return f"{obj.year:04d}-{getattr(obj, 'month', None) or 0:02d}-{getattr(obj, 'day', None) or 0:02d}"


LIST_SORT_KEY = 'content.list'
# The content grid's sort switch (content/_content_grid.html) - the same
# three on every page that shows the grid.
CONTENT_SORTS = ('added', 'date', 'favorites')


@register.filter
def list_sort(request):
  """{{ request|list_sort }} -> 'added' / 'date' / 'favorites': the
  viewer's remembered order for the content list (cmnsd/ui/state.py, key
  'content.list')."""
  from cmnsd.ui.state import get_sort
  return get_sort(request, LIST_SORT_KEY, 'added', CONTENT_SORTS)


@register.filter
def in_list_order(items, request):
  """{% with items=content_list|in_list_order:request %} - the list in the
  viewer's remembered order (list_sort): most recently added first,
  chronologically with undated items last, or the most favorited first. Sorted here rather than in the
  query because the page and the list API (live search) render the same
  template (content/content_list.html) from a generic query."""
  items = list(items)
  sort = list_sort(request)
  if sort == 'date':
    return sorted(items, key=lambda c: (c.year is None, c.year or 0, c.month or 0, c.day or 0, c.name.lower()))
  by_name = sorted(items, key=lambda c: c.name.lower())
  added = sorted(by_name, key=lambda c: c.date_created, reverse=True)  # stable: name order within a moment
  if sort == 'favorites':
    from core.favorites import counts
    number = counts(added)
    return sorted(added, key=lambda c: number.get(c.pk, 0), reverse=True)   # stable: most recently added within a count
  return added


@register.filter
def mark_wholes(items, request):
  """{% for item in items|mark_wholes:request %} - what a content card
  shows about an item beyond itself, for a whole list in three queries:
  - item.has_parts / item.group_size: the whole plus the parts this viewer
    may see - the same number as the item page's Parts section (a book
    with 6 pages: 7) - the count badge;
  - item.transcript: None, or {languages, pages, incomplete} - its own
    transcripts' languages, how many of its (visible) parts have one, and
    whether any is marked incomplete - the transcript badge;
  - item.favorite_count / item.is_favorite: the heart (core/favorites.py);
  - item.event_marks / item.event_kind: the events it documents, after its
    type: "civil record · birth", or a symbol - see event_marks."""
  from collections import defaultdict
  from content.models import Content, Transcript
  from content.languages import Language
  items = list(items)
  ids = [item.pk for item in items]
  parts = defaultdict(set)   # whole -> its visible parts
  for part_id, whole_id in Content.objects.visible_to(request).filter(parent__in=ids).order_by().values_list('pk', 'parent').distinct():
    parts[whole_id].add(part_id)
  whole_of = {part_id: whole_id for whole_id, part_ids in parts.items() for part_id in part_ids}

  own = defaultdict(list)         # item -> its own transcripts' languages, original first
  transcribed_parts = defaultdict(set)
  incomplete = set()
  rows = Transcript.objects.filter(content__in=[*ids, *whole_of]).values_list('content_id', 'language', 'incomplete')
  for content_id, language, is_incomplete in rows:
    item_id = whole_of.get(content_id, content_id)
    if content_id in whole_of:
      transcribed_parts[item_id].add(content_id)
    elif language not in own[item_id]:
      own[item_id].append(language)   # in Transcript's order: the original first
    if is_incomplete:
      incomplete.add(item_id)

  events = event_marks(ids, request)
  labels = dict(Language.choices)
  for item in items:
    item.event_marks, item.event_kind = events.get(item.pk, ([], ''))
    count = len(parts.get(item.pk, ()))
    item.has_parts = bool(count)
    item.group_size = count + 1 if count else 0
    if own.get(item.pk) or transcribed_parts.get(item.pk):
      item.transcript = {
        'languages': [str(labels.get(code, code)) for code in own.get(item.pk, ())],
        'pages': len(transcribed_parts.get(item.pk, ())),
        'incomplete': item.pk in incomplete,
      }
    else:
      item.transcript = None
  from core.favorites import attach
  return attach(items, request)


# Event kinds a card shows by their symbol, not the word: "other"
# says nothing, "historical" adds little to an item that is about history
# anyway, and "residence" little to an address record or a letter.
CARD_SYMBOL_ONLY_EVENT_KINDS = {'other', 'historical', 'residence'}


def event_marks(ids, request):
  """{content id: (marks, word)} - the events each item documents, for its
  card, in one query, only from the events this viewer may see. word: the
  label, for one kind that isn't one of CARD_SYMBOL_ONLY_EVENT_KINDS -
  the card writes "death". Otherwise marks, one {kind, label} per kind in
  Event.Kind's order: the card shows each one's symbol
  (event/_symbol.html), the label on hover - the house for a residence,
  "✱ †" for a birth and a death. Every card with an event gets one or the
  other: a card without either means no event."""
  from collections import defaultdict
  from django.utils.translation import gettext
  from events.models import Event
  kinds = defaultdict(set)
  rows = Event.filter_visibility(Event.objects.filter(content__in=ids), request).order_by().values_list('content', 'kind')
  for content_id, kind in rows:
    kinds[content_id].add(kind)
  labels = dict(Event.Kind.choices)
  labels[Event.Kind.OTHER] = gettext("other event")
  order = list(labels)
  result = {}
  for content_id, found in kinds.items():
    marks = [{'kind': kind, 'label': str(labels[kind])} for kind in sorted(found, key=order.index)]
    word = marks[0]['label'] if len(marks) == 1 and marks[0]['kind'] not in CARD_SYMBOL_ONLY_EVENT_KINDS else ''
    result[content_id] = (marks, word)
  return result


@register.filter
def portrait_from(person, content):
  """{{ person|portrait_from:content }} - whether this photo is the
  person's portrait (their primary Portrait). Uses the batch-attached link
  when a list attached one (Person._attach_portraits), so a row costs no
  query."""
  link = person.primary_portrait_link
  return bool(link and link.content_id == content.pk)


@register.filter
def portrait_choosable(person, request):
  """{% if person|portrait_choosable:request %} - edit mode's avatar pencil:
  there's a portrait to crop, or an image the person is tagged in to make
  one of (content/portraits.py portrait_candidates)."""
  from content.portraits import portrait_candidates
  return bool(portrait_to_crop(person, request.user) or portrait_candidates(person, request))


@register.filter
def inbox_count(user):
  """{{ request.user|inbox_count }} - how many drafts the user has in their
  inbox: content, people and events (content/views/upload.py inbox_total)."""
  from content.views.upload import inbox_total
  return inbox_total(user)


@register.filter
def thumb_url(content, preset):
  """{{ item|thumb_url:'card' }} - the item's thumbnail in a named size
  (content:thumbnail), with ?v= from its own crop (Content.thumb_version)
  when it has one: a changed crop is a new address, so a browser doesn't
  keep showing the previous one."""
  from django.urls import reverse
  url = reverse('content:thumbnail', args=[content.token, preset])
  version = content.thumb_version
  return f'{url}?v={version}' if version else url


@register.filter
def file_info(content):
  """{{ content|file_info }} -> 'JPEG · 4800 × 3600 px · 12.4 MB' - the
  file's format, an image's size as shown (Content.width/height) and the
  size on disk (read now, never stale). '' without a file; a part that
  can't be read is left out."""
  from django.template.defaultfilters import filesizeformat
  if not content.file:
    return ''
  parts = []
  extension = os.path.splitext(content.file.name)[1].lstrip('.').upper()
  if extension:
    parts.append({'JPEG': 'JPEG', 'JPG': 'JPEG', 'TIF': 'TIFF'}.get(extension, extension))
  if content.width and content.height:
    parts.append(f'{content.width} × {content.height} px')
  try:
    parts.append(str(filesizeformat(content.file.size)))
  except (OSError, ValueError):
    pass
  return ' · '.join(parts)


@register.filter
def role_label(role):
  """A person's role on an item as a word ("depicted") - '' for none
  (ContentPerson.Role, issue #471)."""
  from content.models import ContentPerson
  return dict(ContentPerson.Role.choices).get(role or '', '')


@register.filter
def with_role(person, content):
  """{% with person=person|with_role:content %} - their role on that item
  attached (person.content_role), for one chip on its own: what the
  set_person_role action returns."""
  from content.roles import attach_roles
  return attach_roles(content, [person])[0]


@register.filter
def role_counts(items):
  """[(role, label, count)] - the roles a person has on these items
  (item.person_role, set on their page), in ContentPerson.Role's order;
  [] when none has one, or elsewhere (a tag page): no pills."""
  from collections import Counter
  from content.models import ContentPerson
  counts = Counter(getattr(item, 'person_role', '') for item in items)
  return [(role, label, counts[role]) for role, label in ContentPerson.Role.choices if counts[role]]


@register.filter
def card_role(item):
  """The word for how the page's person is on this item, on their page
  (_content_card.html): "author" for a book they wrote, else their role
  ("depicted", "addressee" - item.person_role), or "via migration 1952"
  for related content (item.via); '' elsewhere or unknown."""
  from django.utils.translation import gettext
  if getattr(item, 'by_this_person', False):
    return gettext("author")
  if getattr(item, 'via', None):
    # Related content (Person.get_related_content): through which events.
    return gettext("via %(events)s") % {'events': ', '.join(item.via)}
  return role_label(getattr(item, 'person_role', ''))


@register.filter
def frames_choice(request):
  """Whether this viewer keeps names on photos ('all') or the bare photo
  ('none') - remembered (cmnsd ui_state key content.frames, the switch's
  data-cmnsd-filter-save). The bare photo by default: frames cover what
  people come to see - the switch itself is always there, to be found."""
  from cmnsd.ui.state import get_sort
  return get_sort(request, 'content.frames', 'none', ('all', 'none'))


@register.simple_tag(takes_context=True)
def same_source(context, content):
  """{% same_source content as more %} - {'count', 'url'} for the other items
  with exactly its source (content/sources.py), or None when there are none."""
  from content.sources import same_source as others, source_url
  request = context.get('request')
  items = others(content, request) if request else None
  count = items.count() if items is not None else 0
  return {'count': count, 'url': source_url(content.source)} if count else None


@register.inclusion_tag('core/_filter_chip.html', takes_context=True)
def source_filter(context):
  """{% source_filter %} - on the content list narrowed to a source: "from
  Delpher" - a link to the source when it's a URL - and x for the whole
  list (core/filters)."""
  from django.utils.translation import gettext as _
  from content.sources import source_filter as read
  request = context.get('request')
  found = read(request) if request else None
  if not found:
    return {'chip': None}
  return {'chip': found, 'icon': 'box-arrow-in-down-right', 'text': _("from %(source)s") % {'source': found['name']}, 'href': found['source'] if found['is_url'] else ''}


@register.inclusion_tag('core/_added_fields.html', takes_context=True)
def source_fields(context):
  """{% source_fields %} - inside the list's search form: the source as a
  hidden field, so a search (live too) stays within it."""
  from content.sources import source_filter as read
  request = context.get('request')
  found = read(request) if request else None
  return {'params': found['params'] if found else []}


@register.filter
def source_name(source):
  """{{ content.source|source_name }} - a web address as its site's name
  (Delpher), other text as it is (content/sources.py)."""
  from content.sources import source_name as name
  return name(source)


SNIPPET_LENGTH = 240


@register.simple_tag
def transcript_snippet(text, query=''):
  """{% transcript_snippet transcript.text query %} - a transcript in a
  list (content/transcript_list.html): its text as one plain line, without
  Markdown's marks (bold, table bars, a mention's link - its label stays);
  the start, or with a search the passage around the first hit, the hit
  in <mark>. Escaped here, so it's safe to mark."""
  import re
  from django.utils.html import escape
  from django.utils.safestring import mark_safe
  plain = re.sub(r'\[([^\]]*)\]\([a-z]+:[^)]*\)', r'\1', text or '')   # [label](person:token) -> label
  plain = re.sub(r'^\s*\|?\s*:?-{3,}.*$', ' ', plain, flags=re.M)      # a table's |---|---| row
  plain = re.sub(r'[*_#|]+', ' ', plain)
  plain = ' '.join(plain.split())
  at = plain.casefold().find(query.casefold()) if query else -1
  if at < 0:
    cut = plain[:SNIPPET_LENGTH]
    return mark_safe(escape(cut) + ('…' if len(plain) > SNIPPET_LENGTH else ''))
  start = max(0, at - SNIPPET_LENGTH // 3)
  end = min(len(plain), start + SNIPPET_LENGTH)
  before, hit, after = plain[start:at], plain[at:at + len(query)], plain[at + len(query):end]
  return mark_safe(('…' if start else '') + escape(before) + '<mark>' + escape(hit) + '</mark>' + escape(after) + ('…' if end < len(plain) else ''))
