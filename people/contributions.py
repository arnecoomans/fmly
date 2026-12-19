"""
A person who uses the site (issue #512): their account is linked to them
(Person.related_user, set in the admin), and their page says so - a box
below the profile card, for anyone signed in, with what they added: their
research line. Everything that records who added it (a `user` field),
counted as this viewer may see it, each kind only when there is some.

The lists the links open are the existing ones, narrowed to the user with
?added_by=<username> (core/filters/added_by.py). Places and tags are shown
as trees, where a narrowed list doesn't fit: the box shows the latest few
as chips instead.
"""

from django.http import QueryDict
from django.urls import reverse
from django.utils.translation import ngettext

from cmnsd.models.access import filter_accessible
from core.filters.added_by import PARAM, added_by_url

CHIPS = 8   # places and tags: this many, the latest


def _count(model, request, username, queryset=None):
  """How many the model's list shows for this user: cmnsd's visibility and
  the list's own filter (Model.api_filter_q) - the same as the list."""
  from cmnsd.api.filtering import filter_queryset, visible_queryset
  from cmnsd.api.registry import API_REGISTRY
  entry = API_REGISTRY[model]
  visible = visible_queryset(model, entry, request, queryset)
  params = QueryDict(mutable=True)
  params[PARAM] = username
  found, _query, _errors = filter_queryset(model, entry, visible, params, request)
  return found.values('pk').distinct().count()


def contributions(person, request):
  """{'user', 'rows', 'places', 'tags'} for the box on a person's page, or
  None: no account, or a viewer who isn't signed in. rows: (icon, text,
  url) - each kind of work with a count; places, tags: (count, latest)."""
  user = person.related_user
  viewer = getattr(request, 'user', None)
  if user is None or not (viewer and viewer.is_authenticated):
    return None
  from content.models import Content
  from core.comments import visible_comment_feed
  from core.models import Tag
  from events.models import Event
  from notes.models import Note
  from places.models import Place
  from .models import Person

  rows = []

  def row(icon, count, text, url):
    if count:
      rows.append((icon, text % {'count': count}, url))

  content = _count(Content, request, user.username, Content.objects.listable())   # wholes, as the list
  row('images', content, ngettext("%(count)s photo or document", "%(count)s photos & documents", content), added_by_url(reverse('content:list'), user))
  people = _count(Person, request, user.username)
  row('people', people, ngettext("%(count)s person", "%(count)s people", people), added_by_url(reverse('people:person_list'), user))
  events = filter_accessible(Event.objects.all(), request).filter(user=user).values('pk').distinct().count()
  row('calendar-event', events, ngettext("%(count)s event", "%(count)s events", events), added_by_url(reverse('events:list'), user, kind='all'))
  comments = visible_comment_feed(request).filter(user=user).count()
  row('chat', comments, ngettext("%(count)s comment", "%(count)s comments", comments), added_by_url(reverse('core:comment_list'), user))
  notes = Note.objects.visible_to(request).filter(user=user).count()
  row('journal-text', notes, ngettext("%(count)s note", "%(count)s notes", notes), added_by_url(reverse('notes:list'), user))

  places = Place.objects.filter(user=user).order_by('-date_created', '-pk')
  tags = filter_accessible(Tag.objects.all(), request).filter(user=user).order_by('-date_created', '-pk')
  return {
    'user': user,
    'rows': rows,
    'places': (places.count(), list(places[:CHIPS])),
    'tags': (tags.count(), list(tags[:CHIPS])),
  }
