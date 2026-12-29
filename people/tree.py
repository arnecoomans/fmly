"""
The family tree (people/views/FamilyTreeView.py): everyone of one family
connection (family, or possibly family) this viewer may see, as one graph
- laid out in the browser by ELK (static/js/elkjs, static/js/fmly/tree.js).

Only what this viewer may see is in it - no hidden people with a
disguised name: a disguised box still tells that someone exists, how many
children a couple had, who married whom and, by its row, roughly when
they were born - what a hidden (living) person's visibility is meant to
keep. Relations count only between people in the tree; if hiding someone
splits it, the parts are laid out side by side.

The graph ELK gets (built here, so it's testable without a browser):
- a couple is one node - partners side by side, the one with more
  partners in the middle (remarried: partner, person, partner) - so a
  partner never drifts away, and a couple's children leave from between
  the two (a port per parent set);
- children of one parent set without a partner or children of their own
  ("end points") are stacked in one block, at most STACK_ROWS high: a
  family of twelve takes four boxes' width, not twelve;
- an edge per child (or per stack) from its parents' port.
"""
from collections import defaultdict
import math

from django.conf import settings

BOX_W, BOX_H, GAP = 184, 52, 10     # a person's box; the gap between partners
LEAF_H, LEAF_GAP, STACK_ROWS = 44, 6, 3
LINE_COLOURS = 12                 # tints for settings.FAMILIES (tree.css), round again after


def tree_people(request, connection):
  """The people of this family connection this viewer may see, with what
  a box needs: lifespan (one query) and primary portraits (one query)."""
  from cmnsd.api.registry import API_REGISTRY
  from cmnsd.api.filtering import visible_queryset
  from .models import Person
  people = visible_queryset(Person, API_REGISTRY[Person], request).filter(family_connection=connection)
  people = list(people)
  Person._attach_lifespan(people)
  Person._attach_portraits(people)
  return people


def relations(people):
  """parents, children, partners - {pk: set(pk)} - between these people only."""
  from .models import PersonRelation
  ids = {p.pk for p in people}
  parents, children, partners = defaultdict(set), defaultdict(set), defaultdict(set)
  rows = PersonRelation.objects.filter(person_from__in=ids, person_to__in=ids).values_list('person_from', 'person_to', 'relation_type')
  for a, b, kind in rows:
    if kind == PersonRelation.RelationType.PARENT:
      parents[b].add(a); children[a].add(b)
    elif kind == PersonRelation.RelationType.PARTNER:
      partners[a].add(b); partners[b].add(a)
  return parents, children, partners


def family_line(person):
  """Which of settings.FAMILIES this person was born into - the box's
  tint, matching the birth name the box shows: 1 to LINE_COLOURS in the
  order of FAMILIES (the legend's order), round again after; 0 for any
  other name - so who married
  in stands out. Without a birth name: the married name."""
  families = [family.strip().casefold() for family in settings.FAMILIES if family.strip()]
  name = (person.last_name or person.married_name or '').strip().casefold()
  return families.index(name) % LINE_COLOURS + 1 if name in families else 0


def person_data(person, request):
  """What a box shows - only what this viewer may see: the name (the
  person is visible, or they wouldn't be here), years, gender, the
  portrait only if they may see the photo too, the link only if they may
  open the page (people/privacy.py)."""
  from content.templatetags.content_tags import visible_portrait
  from django.urls import reverse
  birth, death = person.birth, person.death
  born = birth.year_display() if birth else ''
  died = death.year_display() if death else ''
  portrait = visible_portrait(person, request.user)
  # The birth name, as family trees do (the tint follows it too); the
  # full name - married name included - on hover.
  short = ' '.join(part for part in ((person.called_name or (person.given_name or '').split(' ')[0]), person.last_name or person.married_name) if part)
  return {
    'id': person.pk,
    'name': str(person),
    'short': short or str(person),
    'years': f"{born or ''}–{died or ''}" if (born or died or death) else '',
    'gender': person.gender,
    'line': family_line(person),
    'url': person.page_url_for(request.user) or '',
    'portrait': f"{reverse('content:portrait', args=[portrait.content.token, person.token])}?v={portrait.version}" if portrait else '',
    'initials': person.initials(),
    'token': person.token,
  }


def partner_order(members, partners, parents, born_year):
  """The order of a block's partners, left to right, so partners stand
  next to each other: a chain (remarried, and their partner remarried too:
  Jes - Corry - Bert - Nettie) in its own order, from an end; anyone with
  three or more partners in the middle, the others around them by birth."""
  if len(members) <= 2:
    return sorted(members, key=lambda m: (born_year[m], m))
  if all(len(partners[m] & members) <= 2 for m in members):
    ends = sorted((m for m in members if len(partners[m] & members) == 1), key=lambda m: (born_year[m], m))
    order = [ends[0] if ends else min(members)]
    while len(order) < len(members):
      step = sorted(partners[order[-1]] & members - set(order))
      if not step:
        break
      order.append(step[0])
    return order + sorted(members - set(order))
  hub = max(members, key=lambda m: (len(partners[m]), bool(parents[m]), -m))
  others = sorted(members - {hub}, key=lambda m: (born_year[m], m))
  return others[::2][::-1] + [hub] + others[1::2]


def build_graph(people, request):
  """The ELK graph and what the browser draws on it - see the module
  docstring. Returns {'graph', 'blocks', 'edges', 'count'}."""
  parents, children, partners = relations(people)
  by_pk = {p.pk: p for p in people}
  data = {p.pk: person_data(p, request) for p in people}
  born_year = {p.pk: (p.birth.year if p.birth and p.birth.year else 9999) for p in people}

  # Couples (and chains of partners) as one block.
  block_of, blocks = {}, []
  for pk in sorted(by_pk):
    if pk in block_of:
      continue
    members, queue = {pk}, [pk]
    while queue:
      for other in partners[queue.pop()]:
        if other not in members:
          members.add(other); queue.append(other)
    order = partner_order(members, partners, parents, born_year)
    for m in order:
      block_of[m] = len(blocks)
    blocks.append(order)
  offset = {}
  for index, members in enumerate(blocks):
    for i, m in enumerate(members):
      offset[m] = i * (BOX_W + GAP)

  # End points stacked per parent set.
  end_point = lambda pk: not children[pk] and not partners[pk]
  families = defaultdict(list)
  for pk in by_pk:
    if parents[pk]:
      families[tuple(sorted(parents[pk]))].append(pk)
  stacks, stack_of = [], {}
  for parent_set, kids in sorted(families.items()):
    ends = sorted((k for k in kids if end_point(k)), key=lambda k: (born_year[k], k))
    if len(ends) >= 2:
      for k in ends:
        stack_of[k] = len(stacks)
      stacks.append((parent_set, ends))

  nodes, node_by_id, drawn = [], {}, {}
  top = {'elk.alignment': 'TOP', 'elk.portConstraints': 'FIXED_POS'}
  for index, members in enumerate(blocks):
    if len(members) == 1 and members[0] in stack_of:
      continue
    node = {
      'id': f"b{index}", 'width': len(members) * BOX_W + (len(members) - 1) * GAP, 'height': BOX_H, 'layoutOptions': top,
      'ports': [{'id': f"in{m}", 'width': 1, 'height': 1, 'x': offset[m] + BOX_W / 2, 'y': 0, 'layoutOptions': {'elk.port.side': 'NORTH'}} for m in members],
    }
    nodes.append(node); node_by_id[node['id']] = node
    drawn[node['id']] = [{'id': m, 'dx': offset[m], 'dy': 0} for m in members]

  ports = {}
  def parent_port(parent_set):
    if parent_set in ports:
      return ports[parent_set]
    index = block_of[parent_set[0]]
    xs = [offset[p] + BOX_W / 2 for p in parent_set if block_of[p] == index]
    port = f"out{len(ports)}"
    node_by_id[f"b{index}"]['ports'].append({'id': port, 'width': 1, 'height': 1, 'x': (min(xs) + max(xs)) / 2, 'y': BOX_H, 'layoutOptions': {'elk.port.side': 'SOUTH'}})
    ports[parent_set] = port
    return port

  edges = []
  for index, (parent_set, ends) in enumerate(stacks):
    columns, rows = math.ceil(len(ends) / STACK_ROWS), min(STACK_ROWS, len(ends))
    width = columns * BOX_W + (columns - 1) * GAP
    nodes.append({
      'id': f"s{index}", 'width': width, 'height': rows * LEAF_H + (rows - 1) * LEAF_GAP, 'layoutOptions': top,
      'ports': [{'id': f"sin{index}", 'width': 1, 'height': 1, 'x': width / 2, 'y': 0, 'layoutOptions': {'elk.port.side': 'NORTH'}}],
    })
    drawn[f"s{index}"] = [{'id': k, 'dx': (i // STACK_ROWS) * (BOX_W + GAP), 'dy': (i % STACK_ROWS) * (LEAF_H + LEAF_GAP), 'leaf': True} for i, k in enumerate(ends)]
    edges.append({'id': f"e{len(edges)}", 'sources': [parent_port(parent_set)], 'targets': [f"sin{index}"], 'people': list(parent_set) + ends})
  for pk in sorted(by_pk):
    if parents[pk] and pk not in stack_of:
      parent_set = tuple(sorted(parents[pk]))
      edges.append({'id': f"e{len(edges)}", 'sources': [parent_port(parent_set)], 'targets': [f"in{pk}"], 'people': list(parent_set) + [pk]})

  couples = sorted([a, b] for a in by_pk for b in partners[a] if a < b)   # the real pairs, not neighbours in a block
  return {
    'graph': {
      'id': 'root',
      'layoutOptions': {
        'elk.algorithm': 'layered', 'elk.direction': 'DOWN',
        'elk.layered.layering.strategy': 'NETWORK_SIMPLEX',
        'elk.layered.nodePlacement.strategy': 'NETWORK_SIMPLEX',
        'elk.edgeRouting': 'SPLINES', 'elk.layered.edgeRouting.splines.mode': 'CONSERVATIVE',
        'elk.spacing.nodeNode': '30', 'elk.spacing.componentComponent': '120',
        'elk.layered.spacing.nodeNodeBetweenLayers': '90',
        'elk.layered.spacing.edgeEdgeBetweenLayers': '12', 'elk.layered.spacing.edgeNodeBetweenLayers': '14',
        'elk.layered.thoroughness': '30',
      },
      'children': nodes,
      'edges': [{k: v for k, v in e.items() if k != 'people'} for e in edges],
    },
    'blocks': drawn,
    'edge_people': {e['id']: e['people'] for e in edges},
    'couples': couples,
    # For a path between two people (tree.js): the parent links, as
    # couples above are the partner links - only between people in the tree.
    'parents': {pk: sorted(parents[pk]) for pk in by_pk if parents[pk]},
    'people': data,
    'sizes': {'box_w': BOX_W, 'box_h': BOX_H, 'leaf_h': LEAF_H},
    'count': len(people),
  }
