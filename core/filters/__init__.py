"""
A list narrowed by a filter, shown as a chip above it - "added October
2026 x", "added by Anna x", "from Delpher x" - with x the list without it,
and the filter as hidden fields in the list's search form, so a search
(live too) stays within it. One shape for every such filter: chip(), and
core/_filter_chip.html to show it.

- added.py: added in a period (?date_created__gte= / __lt=)
- added_by.py: added by one user (?added_by=<username>, issue #512)
- content/sources.py: from one source (?source=, issue #510) - content only
"""


def chip(request, keys, name):
  """{'name', 'clear_url', 'params'} for a list narrowed by these query
  parameters: clear_url keeps the other parameters (not the page: the list
  without the filter starts again); params, for a search form to carry
  along."""
  rest = request.GET.copy()
  for key in (*keys, 'page'):
    rest.pop(key, None)
  return {
    'name': name,
    'clear_url': f'?{rest.urlencode()}' if rest else request.path,
    'params': [(key, request.GET[key]) for key in keys if request.GET.get(key)],
  }
