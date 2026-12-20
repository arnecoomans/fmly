"""
Tags with how many content items each holds for this viewer - shown on
every tag chip: the tags overview (/tags/), a tag page's child tags, and
the tags on an item's or a person's page.

The count is what the tag's own page shows (TagDetailView): content the
viewer may see, wholes only, an item counted once - also when it's there
because one of its parts carries the tag. Two queries for any number of
tags, not one per tag.
"""

from collections import defaultdict

from cmnsd.models.access import filter_accessible

from .models import Tag


def attach_content_counts(tags, request):
  """What each of `tags` (a list) holds for this viewer: tag.content_count
  (items - a whole once, also for a tag on one of its parts), .people_count,
  .event_count, .note_count, and .count - all of them: a tag on people or
  events only ("Loose end", "Underage wedding") isn't empty. Four queries.
  Returns the list."""
  from content.models import Content
  from events.models import Event
  from notes.models import Note
  from people.models import Person
  tags = list(tags)
  ids = [tag.pk for tag in tags]
  wholes = Content.objects.visible_to(request).listable()
  items = defaultdict(set)
  for tag_id, content_id in wholes.filter(tags__in=ids).values_list('tags', 'pk'):
    items[tag_id].add(content_id)
  for tag_id, content_id in wholes.filter(parts__tags__in=ids).values_list('parts__tags', 'pk'):
    items[tag_id].add(content_id)
  people, events, notes = defaultdict(set), defaultdict(set), defaultdict(set)
  for tag_id, person_id in filter_accessible(Person.objects.filter(tags__in=ids), request).values_list('tags', 'pk'):
    people[tag_id].add(person_id)
  # pk__in: an event's visibility goes by its people - a join that would
  # repeat rows (and tags) per person.
  visible_events = filter_accessible(Event.objects.all(), request).values('pk')
  for tag_id, event_id in Event.objects.filter(tags__in=ids, pk__in=visible_events).values_list('tags', 'pk'):
    events[tag_id].add(event_id)
  for tag_id, note_id in Note.objects.visible_to(request).filter(tags__in=ids).values_list('tags', 'pk'):
    notes[tag_id].add(note_id)
  for tag in tags:
    # The sets themselves, for a total over a tag and those below it
    # (tag_overview): an item under two of them counts once.
    tag.holds = (items[tag.pk], people[tag.pk], events[tag.pk], notes[tag.pk])
    tag.content_count = len(items[tag.pk])
    tag.people_count = len(people[tag.pk])
    tag.event_count = len(events[tag.pk])
    tag.note_count = len(notes[tag.pk])
    tag.count = tag.content_count + tag.people_count + tag.event_count + tag.note_count
  return tags


def attach_event_tags(events, request):
  """Each event's tags as far as this viewer may see them, by name, as
  event.listed_tags - for an event row (event/_event.html, the listed_tags
  filter): two queries for a whole list, not one per row. Returns the list."""
  from events.models import Event
  events = list(events)
  if not events:
    return events
  pairs = list(Event.tags.through.objects.filter(event_id__in=[e.pk for e in events]).values_list('event_id', 'tag_id'))
  visible = {tag.pk: tag for tag in filter_accessible(Tag.objects.filter(pk__in={t for _, t in pairs}).select_related('parent'), request)}
  by_event = defaultdict(list)
  for event_id, tag_id in pairs:
    if tag_id in visible:
      by_event[event_id].append(visible[tag_id])
  for event in events:
    event.listed_tags = sorted(by_event[event.pk], key=_by_name)
  return events


def by_count(tags):
  """Holding most first (items, people, events and notes), then by name - for a short row of chips (an
  item's, a person's, a tag's children): the important tags lead. Not in
  Tag.Meta.ordering: the count depends on the viewer. The tags overview
  stays alphabetical - it's long, you scan it for a name."""
  return sorted(tags, key=lambda tag: (-tag.count, tag.name.casefold()))


def _by_name(tag):
  return tag.name.casefold()


def tag_overview(request):
  """The tags this viewer may see that hold something (items, people,
  events, notes), for /tags/:
  (groups, loose). groups: root tags with children - e.g. "Collection" -
  each with .listed_children (the non-empty ones); loose: the other root
  tags. A tag with nothing in it for this viewer is left out, and a
  group with no non-empty children unless it holds content itself. One
  level of children; deeper levels are on the tag's own page. A tag whose
  parent this viewer may not see counts as a root tag. A group's counts
  are its total: what it and every tag below it holds, each thing once
  (an item in two newspapers is one item under "Krant")."""
  tags = attach_content_counts(filter_accessible(Tag.objects.all(), request), request)
  # A tag under a parent this viewer may not see is one of its own here (visible_path).
  shown = {tag.pk for tag in tags}
  under = lambda tag: tag.parent_id if tag.parent_id in shown else None
  children, below = defaultdict(list), defaultdict(list)
  for tag in tags:
    if under(tag):
      below[tag.parent_id].append(tag)
      if tag.count:
        children[tag.parent_id].append(tag)
  groups, loose = [], []
  for tag in tags:
    if under(tag):
      continue
    if children[tag.pk]:
      tag.listed_children = sorted(children[tag.pk], key=_by_name)
      _total(tag, below)
      groups.append(tag)
    elif tag.count:
      loose.append(tag)
  return sorted(groups, key=_by_name), sorted(loose, key=_by_name)


def _total(tag, below):
  """Set tag's counts to what it and all tags below it hold, each once."""
  totals = [set(held) for held in tag.holds]
  stack, seen = list(below[tag.pk]), {tag.pk}
  while stack:
    node = stack.pop()
    if node.pk in seen:
      continue
    seen.add(node.pk)
    for total, held in zip(totals, node.holds):
      total |= held
    stack.extend(below[node.pk])
  tag.content_count, tag.people_count, tag.event_count, tag.note_count = (len(total) for total in totals)
  tag.count = sum(len(total) for total in totals)


def visible_tag_ids(request):
  """The pks of the tags this viewer may see - once per request (a page
  shows many chips)."""
  cached = getattr(request, '_visible_tag_ids', None)
  if cached is None:
    cached = set(filter_accessible(Tag.objects.all(), request).values_list('pk', flat=True))
    if request is not None:
      request._visible_tag_ids = cached
  return cached


def visible_path(tag, request):
  """The tag and the parents above it this viewer may see, top first,
  ending at the tag. A parent they may not see doesn't exist for them:
  from there up the tag reads as one of its own - no name, no link, no
  place in /tags/ (a private administration of tags above public ones
  leaks nothing). [Indozoektpost, 04] - or [04]."""
  visible = visible_tag_ids(request)
  chain, seen, node = [tag], {tag.pk}, tag.parent
  while node is not None and node.pk in visible and node.pk not in seen:
    chain.append(node)
    seen.add(node.pk)
    node = node.parent
  return list(reversed(chain))


def visible_parent(tag, request):
  """The tag's parent, if this viewer may see it - else None."""
  path = visible_path(tag, request)
  return path[-2] if len(path) > 1 else None


# The tag that marks something to come back to (made by manage.py
# prepare_release) - the
# dashboard lists what carries it under loose ends.
LOOSE_END_SLUG = 'loose-end'


def loose_end_tag():
  return Tag.objects.filter(slug=LOOSE_END_SLUG, parent=None).first()


def descendant_tokens(tag):
  """The tokens of every tag below `tag`, any depth - one query per level
  (a tag's parent picker doesn't offer them: that would make a loop)."""
  tokens, level = [], [tag.pk]
  while level:
    rows = list(Tag.objects.filter(parent__in=level).values_list('pk', 'token'))
    tokens += [token for _pk, token in rows]
    level = [pk for pk, _token in rows]
  return tokens
