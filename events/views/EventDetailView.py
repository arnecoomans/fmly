from django.db.models import Prefetch
from django.views.generic import DetailView

from cmnsd.edit.mode import can_edit, is_edit_mode
from cmnsd.models.access import filter_accessible

from ..models import Event


class EventDetailView(DetailView):
  """events/<token>/ - an event: what, when, who, where, what happened (the
  description and its sources), the items documenting it and the notes
  about it - only what this viewer may see. Visible like the event itself:
  through its people; a historical event, without people, to everyone. A
  deleted event is gone (404).
  In edit mode, for someone with events.change_event: the blocks
  (Event.api_edit_forms) and pickers for its people, places and items
  (EditableRelationsMixin)."""
  model = Event
  slug_field = 'token'
  slug_url_kwarg = 'token'
  context_object_name = 'event'
  template_name = 'event/event_detail.html'

  def get_queryset(self):
    return filter_accessible(Event.objects.all(), self.request)

  def get_object(self, queryset=None):
    from content.models import Content
    event = super().get_object(queryset)
    # The page's lists, as this viewer may see them.
    event.visible_content = list(Content.objects.visible_to(self.request).filter(events=event).select_related('parent'))
    return event

  def get_context_data(self, **kwargs):
    from core.tags import attach_content_counts, by_count
    from people.models import Person
    context = super().get_context_data(**kwargs)
    event, request = self.object, self.request
    # Everyone, as rows - a person this viewer may not see is shown
    # obfuscated (people/_person_row.html), as on the event cards.
    people = Person._attach_portraits(Person._attach_lifespan(event.people.all()))
    context.update({
      'editing': is_edit_mode(request) and can_edit(event, request.user),
      'people': people,
      'places': list(event.places.select_related('parent')),
      # Tags as far as this viewer may see them, each with its count, most first.
      'tags': by_count(attach_content_counts(filter_accessible(event.tags.select_related('parent'), request), request)),
      # Background (issue #464), as far as this viewer may see those events.
      'background': list(filter_accessible(event.background.all(), request)),
      'background_for': list(filter_accessible(event.background_for.all(), request)),
    })
    if context['editing']:
      context['suggested_content'] = suggested_content(event, request)
    context['tokens'] = {
      'people': ','.join(p.token for p in people),
      'places': ','.join(p.token for p in context['places']),
      'tags': ','.join(tag.token for tag in context['tags']),
      'content': ','.join(item.token for item in event.visible_content),
      # Never itself (Event._related refuses it too).
      'background': ','.join([event.token, *(other.token for other in context['background'])]),
    }
    return context


SUGGESTIONS = 40


def suggested_content(event, request):
  """Edit mode: the items its people are in - the likely proof, one click
  to link (event_detail.html "documented by") instead of searching for a
  title. Only items and people this viewer may see; not what's linked
  already; closest in date to the event first, undated last; at most
  SUGGESTIONS (the search picker stays for the rest, and for an event
  without people)."""
  from django.db.models import F, Value
  from django.db.models.functions import Abs, Coalesce
  from content.models import Content
  from people.models import Person
  people = filter_accessible(Person.objects.filter(events=event), request)
  if not people.exists():
    return []
  items = (
    Content.objects.visible_to(request).listable().filter(people__in=people)
    .exclude(pk__in=[item.pk for item in event.visible_content]).distinct()
  )
  if event.year:
    items = items.annotate(distance=Coalesce(Abs(F('year') - Value(event.year)), Value(100_000)))
    return list(items.order_by('distance', 'year', 'name')[:SUGGESTIONS])
  return list(items.order_by(F('year').asc(nulls_last=True), 'name')[:SUGGESTIONS])

