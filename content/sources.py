"""
Items from the same source (issue #510): several items often share theirs -
two screenshots of one page, records found through the same search. An
item's page links to the others: the content list narrowed to that source,
cmnsd's exact filter on a stored field (@api_model(filter_fields=[...,
'source'])): /content/?source=<source>. Exact - no guessing whether two
addresses are the same page: the same text, the same place it came from.
"""

from django.urls import reverse
from urllib.parse import urlencode


def same_source(content, request):
  """The other items this viewer may see with exactly its source - as the
  content list shows them (wholes only), less the item itself and its own
  whole (a part's page shows that already). None without a source."""
  from .models import Content
  if not (content.source or '').strip():
    return None
  return (
    Content.objects.visible_to(request).listable().filter(source=content.source)
    .exclude(pk__in=[pk for pk in (content.pk, content.parent_id) if pk])
  )


def source_url(source):
  return f"{reverse('content:list')}?{urlencode({'source': source})}"


def source_filter(request):
  """For the list's chip: {'source', 'is_url', 'clear_url', 'params'} when
  the address narrows it to a source, else None. As core/added.py's chip:
  clear_url keeps the other parameters; params for the search form."""
  source = (request.GET.get('source') or '').strip()
  if not source:
    return None
  rest = request.GET.copy()
  rest.pop('source', None)
  return {
    'source': source,
    'is_url': source.lower().startswith(('http://', 'https://')),
    'clear_url': f'?{rest.urlencode()}' if rest else request.path,
    'params': [('source', request.GET['source'])],
  }
