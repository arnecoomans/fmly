"""
Items from the same source (issue #510): several items often share theirs -
two screenshots of one page, records found through the same search. An
item's page links to the others: the content list narrowed to that source,
cmnsd's exact filter on a stored field (@api_model(filter_fields=[...,
'source'])): /content/?source=<source>. Exact - no guessing whether two
addresses are the same page: the same text, the same place it came from.
"""

from urllib.parse import urlencode, urlsplit

from django.urls import reverse

# A web address as the name of its site (issue #511): www.delpher.nl/... reads
# "Delpher". By hand, not by rule: archive names are compound words a rule
# can't split ("Nationaalarchief"). A host not here shows as itself
# (example.com) - never wrong, just less polished: add a line when one
# bothers. A subdomain finds its parent (geheugen.delpher.nl -> Delpher).
SOURCE_NAMES = {
  'delpher.nl': 'Delpher',
  'cbgverzamelingen.nl': 'CBG Verzamelingen',
  'cbgfamiliewapens.nl': 'CBG Familiewapens',
  'nationaalarchief.nl': 'Nationaal Archief',
  'hetutrechtsarchief.nl': 'Het Utrechts Archief',
  'haagsgemeentearchief.nl': 'Haags Gemeentearchief',
  'stadsarchief.rotterdam.nl': 'Stadsarchief Rotterdam',
  'archief.amsterdam': 'Stadsarchief Amsterdam',
  'stadsarchiefdelft.nl': 'Stadsarchief Delft',
  'geldersarchief.nl': 'Gelders Archief',
  'noord-hollandsarchief.nl': 'Noord-Hollands Archief',
  'erfgoedleiden.nl': 'Erfgoed Leiden',
  'historischcentrumlimburg.nl': 'Historisch Centrum Limburg',
  'bhic.nl': 'BHIC',
  'studiezaal.nijmegen.nl': 'Regionaal Archief Nijmegen',
  'openarchieven.nl': 'Open Archieven',
  'openarch.nl': 'Open Archieven',
  'allefriezen.nl': 'AlleFriezen',
  'allegroningers.nl': 'AlleGroningers',
  'krantenbankzeeland.nl': 'Krantenbank Zeeland',
  'greetsgenealogie.nl': 'Greets Genealogie',
  'geneanet.org': 'Geneanet',
  'myheritage.nl': 'MyHeritage',
  'myheritage.com': 'MyHeritage',
  'familysearch.org': 'FamilySearch',
  'books.google.nl': 'Google Books',
  'books.google.com': 'Google Books',
  'wikipedia.org': 'Wikipedia',
  'wikimedia.org': 'Wikimedia Commons',
  'staatsbibliothek-berlin.de': 'Staatsbibliothek zu Berlin',
  'digitalcollections.universiteitleiden.nl': 'Universiteit Leiden',
  'dbnl.org': 'DBNL',
  'npostart.nl': 'NPO Start',
  'facebook.com': 'Facebook',
}


def is_url(source):
  return (source or '').strip().lower().startswith(('http://', 'https://'))


def source_host(source):
  """A web address's host without www. - '' for anything else."""
  source = (source or '').strip()
  return (urlsplit(source).hostname or '').removeprefix('www.') if is_url(source) else ''


def named_as(host):
  """The SOURCE_NAMES entry a host finds - itself, else its parent domains
  (geheugen.delpher.nl -> delpher.nl) - or None."""
  parts = host.split('.')
  for i in range(len(parts) - 1):
    key = '.'.join(parts[i:])
    if key in SOURCE_NAMES:
      return key
  return None


def source_name(source):
  """How a source reads outside edit mode: a web address as its site's name
  (SOURCE_NAMES), else its host without www.; any other text as it is."""
  source = (source or '').strip()
  host = source_host(source)
  if not host:
    return source
  key = named_as(host)
  return SOURCE_NAMES[key] if key else host


def source_names_overview():
  """For housekeeping (issue #513): the list of names, and the hosts that
  have none - from every item's source, whoever may see it.
  (named, unnamed): named - [(name, [hosts on the list], count)] in the
  list's order, a name its hosts together; unnamed - [(host, count)], most
  used first: the candidates to add."""
  from collections import Counter
  from .models import Content
  by_key, unnamed = Counter(), Counter()
  for source in Content.objects.exclude(source='').values_list('source', flat=True):
    host = source_host(source)
    if host:
      key = named_as(host)
      if key:
        by_key[key] += 1
      else:
        unnamed[host] += 1
  named = {}
  for key, name in SOURCE_NAMES.items():
    hosts, count = named.get(name, ([], 0))
    named[name] = (hosts + [key], count + by_key[key])
  return (
    [(name, hosts, count) for name, (hosts, count) in named.items()],
    sorted(unnamed.items(), key=lambda row: (-row[1], row[0])),
  )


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
  """For the list's chip (core/filters chip()) when the address narrows it
  to a source, else None - with the source itself and whether it's a URL,
  for the chip's link."""
  from core.filters import chip
  source = (request.GET.get('source') or '').strip()
  if not source:
    return None
  return {**chip(request, ('source',), source_name(source)), 'source': source, 'is_url': is_url(source)}
