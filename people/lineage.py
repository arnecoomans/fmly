"""The family as a graph in memory, and the line between two people in it
(issue #506) - what the relationship label (RelationshipLabel) and *your
line* on a person's page both go by.

graph(): every parent and partner link in one query - a few hundred rows,
so no walking generation by generation and no depth limit. Deleted people
aren't in it (as FamilyShorthand._drop_deleted): a deleted parent breaks
the line through them, as it drops the siblings through them.

relation(viewer, person): blood first - a direct line when one descends
from the other, else from the closest common ancestor down two branches;
only without a common ancestor through a marriage, as few as possible (an
aunt by marriage: the uncle's wife). lineage(pk): everyone in pk's direct
line - the chain icon in a family block.
"""
import heapq
from collections import defaultdict, deque
from dataclasses import dataclass, field

UP, DOWN, PARTNER = 'up', 'down', 'partner'


@dataclass
class Graph:
  parents: dict = field(default_factory=lambda: defaultdict(set))
  children: dict = field(default_factory=lambda: defaultdict(set))
  partners: dict = field(default_factory=lambda: defaultdict(set))

  def ancestors(self, pk, max_depth=None):
    """{ancestor_pk: (distance, the one below it on the way to pk)} - pk
    itself at (0, None). Breadth-first: each at its shortest distance."""
    found = {pk: (0, None)}
    queue = deque([pk])
    while queue:
      current = queue.popleft()
      depth = found[current][0]
      if max_depth is not None and depth >= max_depth:
        continue
      for parent in self.parents.get(current, ()):
        if parent not in found:
          found[parent] = (depth + 1, current)
          queue.append(parent)
    return found


def graph():
  from .models import Person, PersonRelation
  family = Graph()
  deleted = Person.Status.DELETED
  links = (
    PersonRelation.objects
    .filter(relation_type__in=(PersonRelation.RelationType.PARENT, PersonRelation.RelationType.PARTNER))
    .exclude(person_from__status=deleted).exclude(person_to__status=deleted)
    .values_list('person_from', 'person_to', 'relation_type')
  )
  for a, b, kind in links:
    if kind == PersonRelation.RelationType.PARENT:
      family.parents[b].add(a)
      family.children[a].add(b)
    else:
      family.partners[a].add(b)
      family.partners[b].add(a)
  return family


def common_ancestor(family, a, b, max_depth=None):
  """The closest common ancestor of a and b - (pk, a's ancestors, b's
  ancestors) - or None. Closest: the shortest way through it; one way
  only, never several at once (double cousins)."""
  mine, theirs = family.ancestors(a, max_depth), family.ancestors(b, max_depth)
  common = set(mine) & set(theirs)
  if not common:
    return None
  # min() over a sorted list: the same one each time on a tie.
  closest = min(sorted(common), key=lambda pk: mine[pk][0] + theirs[pk][0])
  return closest, mine, theirs


@dataclass
class Relation:
  """How a person and the viewer are related, as pks.

  direct: one is the other's ancestor - `steps`, the eldest first, down to
  the youngest (*your line*).
  Otherwise from the closest common ancestor - `top` (with its partner
  when that's the other parent on both sides: full siblings via father and
  mother) - down two branches: `theirs` to the person, `yours` to the
  viewer, neither including the top. `married`: someone married in, from
  the person towards their partner in the family - [(pk, edge)], edge
  'partner' or a step through the family by marriage; the end of
  `theirs` (or the top) is that partner.
  """
  direct: bool
  steps: list = field(default_factory=list)
  top: list = field(default_factory=list)
  theirs: list = field(default_factory=list)
  yours: list = field(default_factory=list)
  married: list = field(default_factory=list)

  def pks(self):
    return [*self.steps, *self.top, *self.theirs, *self.yours, *(pk for pk, edge in self.married)]


def relation(family, viewer_pk, person_pk):
  """How person is related to the viewer (Relation), or None when they
  aren't (or are the same). Blood first; only without a common ancestor
  the way through a marriage, as few as possible."""
  if viewer_pk == person_pk:
    return None
  married, anchor = [], person_pk
  found = common_ancestor(family, person_pk, viewer_pk)
  if not found:
    path = _married_line(family, person_pk, viewer_pk)
    if path is None:
      return None
    # From the first one on the way who's blood family of the viewer.
    for k, (pk, edge) in enumerate(path):
      found = common_ancestor(family, pk, viewer_pk)
      if found:
        break
    married, anchor = path[:k], path[k][0]
  top, mine, theirs = found
  down_theirs, down_yours = _below(top, mine), _below(top, theirs)
  if not married and top in (person_pk, viewer_pk):
    return Relation(direct=True, steps=[top] + (down_yours if top == person_pk else down_theirs))
  couple = [top]
  if down_theirs and down_yours:
    shared = family.parents.get(down_theirs[0], set()) & family.parents.get(down_yours[0], set())
    couple += sorted(shared - {top})[:1]
  return Relation(direct=False, top=couple, theirs=down_theirs, yours=down_yours, married=married)


def _below(top, found):
  """From just below `top` down to where `found` (ancestors()) started."""
  chain = []
  pk = found[top][1]
  while pk is not None:
    chain.append(pk)
    pk = found[pk][1]
  return chain


def lineage(family, pk):
  """Everyone in pk's direct line - ancestors and descendants, not pk."""
  found = set()
  for links in (family.parents, family.children):
    queue = deque([pk])
    while queue:
      for nxt in links.get(queue.popleft(), ()):
        if nxt not in found and nxt != pk:
          found.add(nxt)
          queue.append(nxt)
  return found


def distances(family, pk, viewer_pk):
  """(from pk, from the viewer) to their closest common ancestor - for
  the word (RelationshipLabel.label_for) - or None."""
  found = common_ancestor(family, pk, viewer_pk)
  if not found:
    return None
  top, mine, theirs = found
  return mine[top][0], theirs[top][0]


def _married_line(family, start, goal):
  """Shortest way with as few partner steps as possible: (partners,
  steps) as the cost, smallest first."""
  best = {start: (0, 0)}
  came_from = {start: (None, None)}
  queue = [(0, 0, start)]
  while queue:
    partners, length, pk = heapq.heappop(queue)
    if pk == goal:
      break
    if (partners, length) > best[pk]:
      continue
    for nxt, edge in _neighbours(family, pk):
      cost = (partners + (edge == PARTNER), length + 1)
      if nxt not in best or cost < best[nxt]:
        best[nxt] = cost
        came_from[nxt] = (pk, edge)
        heapq.heappush(queue, (*cost, nxt))
  if goal not in came_from:
    return None
  path, edges = [goal], []
  pk = goal
  while came_from[pk][0] is not None:
    previous, edge = came_from[pk]
    path.append(previous)
    edges.append(edge)
    pk = previous
  path.reverse()
  edges.reverse()
  return [(pk, edges[i] if i < len(edges) else None) for i, pk in enumerate(path)]


def _neighbours(family, pk):
  for parent in sorted(family.parents.get(pk, ())):
    yield parent, UP
  for child in sorted(family.children.get(pk, ())):
    yield child, DOWN
  for partner in sorted(family.partners.get(pk, ())):
    yield partner, PARTNER
