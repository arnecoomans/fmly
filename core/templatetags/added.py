from django import template
from django.utils.translation import gettext as _

register = template.Library()


@register.inclusion_tag('core/_filter_chip.html', takes_context=True)
def added_filter(context):
  """{% added_filter %} - on a list narrowed to a period (core/filters/
  added.py): "added 6 – 12 oktober 2026 x", the x the list without it."""
  from core.filters.added import added_filter as read
  request = context.get('request')
  found = read(request) if request else None
  return {'chip': found, 'icon': 'calendar-plus', 'text': _("added %(period)s") % {'period': found['name']} if found else ''}


@register.inclusion_tag('core/_filter_chip.html', takes_context=True)
def added_by_filter(context):
  """{% added_by_filter %} - on a list narrowed to what one user added
  (core/filters/added_by.py, issue #512): "added by Anna x"."""
  from core.filters.added_by import added_by_filter as read
  request = context.get('request')
  found = read(request) if request else None
  return {'chip': found, 'icon': 'person-plus', 'text': _("added by %(name)s") % {'name': found['name']} if found else ''}


@register.inclusion_tag('core/_added_fields.html', takes_context=True)
def added_fields(context):
  """{% added_fields %} - inside a list's search form: the filters above as
  hidden fields - the period and who added them - so a search (live too)
  stays within them."""
  from core.filters.added import added_filter
  from core.filters.added_by import added_by_filter
  request = context.get('request')
  params = []
  for read in (added_filter, added_by_filter):
    found = read(request) if request else None
    params += found['params'] if found else []
  return {'params': params}
