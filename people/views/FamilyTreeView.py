from django.conf import settings
from django.utils.translation import gettext_lazy as _
from django.views.generic import TemplateView

from ..models import Person
from ..tree import LINE_COLOURS, build_graph, tree_people


class FamilyTreeView(TemplateView):
  """/people/tree/ (family) and /people/tree/possibly-family/ - everyone of
  that family connection this viewer may see, as one graph (people/tree.py
  builds it, static/js/fmly/tree.js lays it out with ELK and draws it).
  Public like the people list: what's in it follows each person's
  visibility, so a visitor sees the public part, or the empty state.
  ?person=<token> opens centred on that person."""
  template_name = 'people/family_tree.html'
  connection = Person.FamilyConnection.FAMILY
  TITLES = {
    Person.FamilyConnection.FAMILY: _("family tree"),
    Person.FamilyConnection.POSSIBLY_FAMILY: _("possibly family"),
  }

  def get_context_data(self, **kwargs):
    context = super().get_context_data(**kwargs)
    people = tree_people(self.request, self.connection)
    context['tree'] = build_graph(people, self.request) if people else None
    context['connection'] = self.connection
    context['title'] = self.TITLES[self.connection]
    # The legend: each family with its tint, as tree.family_line numbers them.
    families = [name.strip() for name in settings.FAMILIES if name.strip()]
    context['families'] = [(name, index % LINE_COLOURS + 1) for index, name in enumerate(families)]
    # The viewer's own person, when they're in this tree: where a path starts.
    me = getattr(self.request.user, 'person', None) if self.request.user.is_authenticated else None
    context['me'] = me.pk if me and context['tree'] and str(me.pk) in {str(k) for k in context['tree']['people']} else ''
    context['focus'] = (self.request.GET.get('person') or '').strip()
    return context
