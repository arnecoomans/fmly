from django import template

register = template.Library()


@register.inclusion_tag('core/_added_filter.html', takes_context=True)
def added_filter(context):
  """{% added_filter %} - on a list narrowed to a period (core/added.py):
  "added 6 – 12 oktober 2026 ×", the × the list without it."""
  from core.added import added_filter as read
  request = context.get('request')
  return {'added': read(request) if request else None}


@register.inclusion_tag('core/_added_fields.html', takes_context=True)
def added_fields(context):
  """{% added_fields %} - inside a list's search form: the period as hidden
  fields, so a search (live too) stays within it."""
  from core.added import added_filter as read
  request = context.get('request')
  added = read(request) if request else None
  return {'params': added['params'] if added else []}
