from django import template

register = template.Library()


@register.filter
def relation_to_user(person, request):
  """{{ person|relation_to_user:request }} - a bare {{ person.get_relation_to_user }}
  would call it with request=None (its default), not the real request, since
  Django templates only auto-call a method with no required arguments and
  can't pass one through variable lookup. This filter is the only way to
  actually hand the real request through."""
  return person.get_relation_to_user(request)


@register.filter
def line_to_user(person, request):
  """{% with line=person|line_to_user:request %} - *your line*, or how
  they're related to the viewer (Person.line_to)."""
  return person.line_to(person.viewer_of(request))


@register.filter
def in_lineage(person, request):
  """{% with in_lineage=person|in_lineage:request %} - the viewer's
  ancestors and descendants: the chain icon in the family block
  (_person_row.html)."""
  return person.in_lineage(person.viewer_of(request))


@register.filter
def suggested_parents(person, request):
  """{% with suggestions=person|suggested_parents:request %} - with one
  parent known, the likely other parent: [(person, 'partner' | 'co-parent')]
  (people/relatives.py)."""
  from people.relatives import suggested_parents as suggest
  return suggest(person, request)


@register.filter
def suggested_partners(person, request):
  """{% with suggestions=person|suggested_partners:request %} - the other
  parents of this person's children who aren't a partner yet:
  [(person, 'co-parent')] (people/relatives.py)."""
  from people.relatives import suggested_partners as suggest
  return suggest(person, request)
