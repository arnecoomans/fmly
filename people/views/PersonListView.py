from django.utils.translation import gettext_lazy as _
from django.views.generic import ListView

from cmnsd.api.filtering import build_list, list_context
from ..models import Person


class PersonListView(ListView):
  """/people/ - every person visible to this viewer, unpaginated, grouped
  A-Z (person/person_list.html). Visibility, status and ?q=/field
  filtering all come from cmnsd.api.filtering.build_list(), the same
  function the API's list endpoint uses, so this page and
  GET api/person/?... always agree on who is listed.

  private=True people are included on purpose (unlike PersonDetailView):
  they're part of the tree, the row just renders them without a link.

  ?family_connection= family (the default when absent) / possibly_family
  / outsider, or empty for everyone - the filter links above the list.

  ?family_name=Bake: everyone born or married with that name (Person.
  api_filter_q, issue #504) - a chip with ×; then everyone by default,
  family or not: a name doesn't say which. Under it, up to five names
  that hold it (people/names.py related_family_names), and a search.
  The archive's own families (settings.FAMILIES) as pills above the list.

  ?order= added / born, or empty for by name (the default): pills on the
  right of the list's bar, every other filter kept (people/ordering.py,
  issue #507). Order, groups and pills are made in the list template
  (person/person_list.html), so live search - the API, the same template
  - keeps them; the search form carries it along. Not remembered:
  /people/ opens A-Z."""
  model = Person
  template_name = 'people/person_list.html'

  CONNECTION_FILTERS = (
    ('family', _('family')), ('possibly_family', _('possibly family')),
    ('outsider', _('outsiders')), ('', _('all')),
  )

  def get(self, request, *args, **kwargs):
    params = request.GET.copy()
    self.family_name = params.get('family_name', '').strip()
    # A family name or who added them (?added_by=, issue #512) doesn't say
    # family or not: then everyone by default.
    params.setdefault('family_connection', '' if self.family_name or params.get('added_by') else Person.FamilyConnection.FAMILY)
    self.connection = params['family_connection']
    self.result = build_list(Person, request, params=params)
    return super().get(request, *args, **kwargs)

  def get_queryset(self):
    return self.result['objects']

  def get_context_data(self, **kwargs):
    context = super().get_context_data(**kwargs)
    context.update(list_context(Person, self.result, self.request))
    context['connection_filters'] = self.CONNECTION_FILTERS
    context['active_connection'] = self.connection
    context['family_name'] = self.family_name
    from ..ordering import order_of
    context['active_order'] = order_of(self.request.GET.get('order', ''))
    # The archive's families (settings.FAMILIES): a pill each - the one
    # shown marked, its pill then the way back.
    from django.conf import settings
    context['families'] = [
      (name, name.casefold() == self.family_name.casefold())
      for name in getattr(settings, 'FAMILIES', []) if name.strip()
    ]
    if self.family_name:
      # The chip's ×: the list without the name - search and connection kept.
      rest = self.request.GET.copy()
      rest.pop('family_name', None)
      context['family_name_clear'] = f"?{rest.urlencode()}" if rest else self.request.path
      context['family_name_chip'] = {'clear_url': context['family_name_clear']}   # core/_filter_chip.html
      # Names that hold it (de Menthon Bake), suggested - as far as this
      # viewer may see those people; then a free-text search for the name.
      from cmnsd.api.filtering import visible_queryset
      from cmnsd.api.registry import API_REGISTRY
      from ..names import related_family_names
      context['related_names'], context['related_more'] = related_family_names(
        self.family_name, visible_queryset(Person, API_REGISTRY[Person], self.request),
      )
    return context
