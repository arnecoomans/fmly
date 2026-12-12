"""The family as a graph in memory, and the line between two people in it
(issue #506) - what the relationship label (RelationshipLabel) and *your
line* on a person's page both go by.

graph(): every parent and partner link in one query - a few hundred rows,
so no walking generation by generation and no depth limit. Deleted people
aren't in it (as FamilyShorthand._drop_deleted): a deleted parent breaks
the line through them, as it drops the siblings through them.

line(viewer, person): blood first - up from both to the closest common
ancestor, then down; only without a common ancestor partner steps too, as
few as possible (an aunt by marriage: father, uncle, his wife).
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
class Step:
  pk: int
  # How the line goes on from here to the next one, towards the viewer.
  edge: str = None
  # With whom, at the top: a common ancestor's partner who's the other
  # parent on both sides (full siblings, via father and mother).
  with_pk: int = None
  # (from the person, from the viewer) to the closest common ancestor -
  # for the word (RelationshipLabel's _LABELS); None for someone married in.
  distances: tuple = None


def line(family, viewer_pk, person_pk):
  """The steps from person to viewer, both included, or None when they
  aren't related (or are the same). Blood first; partner steps only
  without a common ancestor."""
  if viewer_pk == person_pk:
    return None
  found = common_ancestor(family, person_pk, viewer_pk)
  if found:
    steps = _blood_line(family, *found)
  else:
    steps = _married_line(family, person_pk, viewer_pk)
    if steps is None:
      return None
  for step in steps:
    step.distances = _distances(family, step.pk, viewer_pk)
  return steps


def _blood_line(family, top, mine, theirs):
  """Up from the person to `top`, then down to the viewer."""
  up = []
  pk = top
  while pk is not None:           # top, ..., the person
    up.append(pk)
    pk = mine[pk][1]
  down = []
  pk = theirs[top][1]
  while pk is not None:           # below top, ..., the viewer
    down.append(pk)
    pk = theirs[pk][1]
  path = list(reversed(up)) + down
  steps = []
  for i, pk in enumerate(path):
    edge = None if i == len(path) - 1 else (UP if pk != top and i < len(up) - 1 else DOWN)
    steps.append(Step(pk, edge))
  # A couple at the top: the other parent of both the ones below it.
  i = len(up) - 1
  if 0 < i < len(path) - 1:
    shared = family.parents.get(path[i - 1], set()) & family.parents.get(path[i + 1], set())
    others = sorted(shared - {top})
    if others:
      steps[i].with_pk = others[0]
  return steps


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
  return [Step(pk, edges[i] if i < len(edges) else None) for i, pk in enumerate(path)]


def _neighbours(family, pk):
  for parent in sorted(family.parents.get(pk, ())):
    yield parent, UP
  for child in sorted(family.children.get(pk, ())):
    yield child, DOWN
  for partner in sorted(family.partners.get(pk, ())):
    yield partner, PARTNER


def _distances(family, pk, viewer_pk):
  found = common_ancestor(family, pk, viewer_pk)
  if not found:
    return None
  top, mine, theirs = found
  return mine[top][0], theirs[top][0]
