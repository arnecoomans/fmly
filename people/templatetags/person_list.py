from django import template

from ..ordering import order_links, person_groups as _person_groups

register = template.Library()


@register.filter
def person_groups(people, request):
  """{% with index=person_list|person_groups:request %} - the people list
  grouped in the order of ?order= (people/ordering.py, issue #507): A-Z,
  by month added or by century born. Read from the request, so the page
  and the API's live search (same template) agree."""
  return _person_groups(people, request.GET.get('order', '') if request else '')


@register.filter
def person_orders(request):
  """{% for label, href, active in request|person_orders %} - the order
  pills in the list's bar (people/ordering.py order_links)."""
  return order_links(request)
