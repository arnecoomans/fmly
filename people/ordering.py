"""
The people list in another order (issue #507): by name - A-Z, the default
- by when they were added, or by when they were born. ?order=added /
?order=born, not remembered: /people/ opens A-Z.

The list isn't paginated and every row already has its birth batch-
attached (PersonQuerySet.for_list), so the order and the groups are made
here, in Python, from what the template has: the same on the page and in
the API's live search, which render the same list template.

person_groups() returns what cmnsd's group_by_initial returns - letters
for the jump bar, groups for the list - so one template shows all three:
  name:  A-Z, as before;
  added: a month each, newest first ('december 2026');
  born:  a century each, oldest first ('1800–1899'); no known birth year
         last, under 'unknown', by name.
"""

from django.utils import timezone
from django.utils.dateformat import format as date_format
from django.utils.translation import gettext_lazy as _

from cmnsd.templatetags.list_filters import group_by_initial

NAME, ADDED, BORN = '', 'added', 'born'
ORDERS = (
  (NAME, _('name')),
  (ADDED, _('recently added')),
  (BORN, _('born')),
)


def order_of(value):
  """The order asked for, or by name for anything else."""
  return value if value in dict(ORDERS) else NAME


def _name_key(person):
  return tuple((getattr(person, field, '') or '').casefold() for field in ('last_name', 'given_name', 'called_name'))


def _grouped(keyed):
  """[(group key, short label, heading, anchor, person)], in order -> the
  letters/groups structure; groups in the order they first appear."""
  groups = {}
  for key, short, heading, anchor, person in keyed:
    group = groups.setdefault(key, {'letter': heading, 'short': short, 'anchor': anchor, 'items': []})
    group['items'].append(person)
  groups = list(groups.values())
  letters = [{'letter': group['short'], 'anchor': group['anchor'], 'count': len(group['items'])} for group in groups]
  return {'letters': letters, 'groups': groups}


def _by_added(people):
  people = sorted(people, key=lambda person: (person.date_created, person.pk), reverse=True)
  keyed = []
  for person in people:
    when = timezone.localtime(person.date_created)
    keyed.append(((when.year, when.month), date_format(when, 'M Y'), date_format(when, 'F Y'),
                  f'added-{when:%Y-%m}', person))
  return _grouped(keyed)


def _birth_key(person):
  birth = person.birth
  year = getattr(birth, 'year', None)
  if year is None:
    return None
  return (year, getattr(birth, 'month', None) or 0, getattr(birth, 'day', None) or 0)


def _by_born(people):
  dated, undated = [], []
  for person in people:
    key = _birth_key(person)
    (dated if key else undated).append((key, person))
  dated.sort(key=lambda pair: (pair[0], _name_key(pair[1])))
  undated.sort(key=lambda pair: _name_key(pair[1]))
  keyed = []
  for key, person in dated:
    century = key[0] // 100 * 100
    keyed.append((century, str(century), f'{century}–{century + 99}', f'born-{century}', person))
  for _key, person in undated:
    keyed.append((None, _('unknown'), _('unknown'), 'born-unknown', person))
  return _grouped(keyed)


def order_links(request):
  """[(label, href, active)] - the list in each order, everything else in
  the address kept; by name without ?order=. Relative ('?...'), so the
  same links work in the API's live-search fragment: its request has the
  page's parameters (bar 'format', the API's own)."""
  params = request.GET.copy()
  params.pop('format', None)
  active = order_of(params.pop('order', [''])[-1])
  links = []
  for value, label in ORDERS:
    query = params.copy()
    if value:
      query['order'] = value
    links.append((label, f'?{query.urlencode()}' if query else '?', value == active))
  return links


def person_groups(people, order):
  """The list in `order` (ORDERS), grouped - see the module docstring."""
  order = order_of(order)
  if order == ADDED:
    return _by_added(people)
  if order == BORN:
    return _by_born(people)
  return group_by_initial(people, 'last_name')
