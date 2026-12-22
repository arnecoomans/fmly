"""The newspaper a Delpher source comes from - for the delpher_sources
command, which tags newspaper items with it (a tag under "Krant") - and
its date, for delpher_dates.

Delpher (delpher.nl, the KB's digitised newspapers) has no open metadata
for the older newspapers (its OAI service wants an API key), but the page
of an article says it in its title: "Trouw » 24 nov 1994 - Art. 173 |
Delpher". The paper is what's before "»", its short name what's before
" : " (the subtitle: "De locomotief : Samarangsch handels- en
advertentie-blad"). Short, also because a ":" in a tag name would split it
into a parent and a child (CMNSD_PARENT_COMPOUNDER).
"""
import html
import re
import unicodedata
import urllib.request
from urllib.parse import quote, urlparse

USER_AGENT = 'Mozilla/5.0 (compatible; fmly archive)'


def is_newspaper_url(source):
  """A Delpher newspaper page - not its magazines, books or Geheugen."""
  url = urlparse((source or '').strip())
  return url.netloc.endswith('delpher.nl') and '/kranten/' in url.path


def fetch_title(url, timeout=30):
  """The page's <title>, or None. The link is quoted first: a stored
  search can hold characters a request can't (“)."""
  request = urllib.request.Request(quote(url.strip(), safe=':/?&=%#+;,'), headers={'User-Agent': USER_AGENT})
  with urllib.request.urlopen(request, timeout=timeout) as response:
    page = response.read().decode('utf-8', 'replace')
  match = re.search(r'<title>([^<]*)</title>', page)
  return html.unescape(match.group(1)).strip() if match else None


def paper_name(title):
  """'Trouw » 24 nov 1994 - Art. 173 | Delpher' -> 'Trouw'; the subtitle
  goes: 'De locomotief : Samarangsch …' -> 'De locomotief'. None for a
  title that doesn't read like that ('Niet gevonden | Delpher')."""
  if not title or ' » ' not in title:
    return None
  name = title.split(' » ', 1)[0]
  name = re.split(r'\s+:\s+|\s*;\s*', name, maxsplit=1)[0].strip()
  return name or None


# Delpher's months, as its titles write them: "10 sep 1891", "03 maa 1930".
MONTHS = {
  'jan': 1, 'feb': 2, 'maa': 3, 'mrt': 3, 'mar': 3, 'apr': 4, 'mei': 5, 'may': 5, 'jun': 6,
  'jul': 7, 'aug': 8, 'sep': 9, 'okt': 10, 'oct': 10, 'nov': 11, 'dec': 12,
}


def paper_date(title):
  """'Trouw » 24 nov 1994 - Art. 173 | Delpher' -> date(1994, 11, 24); None
  for a title without one, or a day that can't be."""
  import datetime
  match = re.search(r' » (\d{1,2}) ([a-z]{3})[a-z]* (\d{4})\b', title or '', re.IGNORECASE)
  if not match or match.group(2).lower() not in MONTHS:
    return None
  try:
    return datetime.date(int(match.group(3)), MONTHS[match.group(2).lower()], int(match.group(1)))
  except ValueError:
    return None


def normalised(name):
  """For comparing names: no case, no punctuation, 'ĳ' as 'ij'."""
  name = unicodedata.normalize('NFKC', name).casefold()
  return ' '.join(re.sub(r'[^\w]+', ' ', name).split())


def paper_tag(parent, name, dry_run=False):
  """The tag under `parent` for this paper, what was done for it and its
  name before - 'found', 'renamed' (from a longer name: 'Het Vaderland - staat- en …'
  becomes 'Het Vaderland') or 'created' (owner, visibility and status of
  the parent). Found ignores case and punctuation: 'De Locomotief' stays.
  With dry_run nothing is saved (a created tag is unsaved)."""
  from core.models import Tag
  wanted = normalised(name)
  children = list(parent.children.exclude(status=Tag.Status.DELETED))
  for tag in children:
    if normalised(tag.name) == wanted:
      return tag, 'found', tag.name
  for tag in children:
    if normalised(tag.name).startswith(wanted + ' '):
      before, tag.name = tag.name, name
      if not dry_run:
        tag.save()
      return tag, 'renamed', before
  tag = Tag(name=name, parent=parent, user=parent.user, visibility=parent.visibility, status=Tag.Status.PUBLISHED)
  if not dry_run:
    tag.save()
  return tag, 'created', ''
