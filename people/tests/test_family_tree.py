import json

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings

from people.models import Person, PersonRelation


@override_settings(FAMILIES=['Coomans', 'Bake'])
class FamilyTreeTests(TestCase):
  """/people/tree/ and /people/tree/possibly-family/ (FamilyTreeView,
  people/tree.py): only who this viewer may see, a couple as one block,
  end points stacked."""

  def setUp(self):
    self.user = get_user_model().objects.create(username='member')
    self.user.save()
    self.client.force_login(self.user)

  def person(self, given, last='Coomans', **fields):
    fields.setdefault('visibility', 'c')
    fields.setdefault('family_connection', 'family')
    fields.setdefault('user', self.user)
    return Person.objects.create(given_name=given, last_name=last, status='p', **fields)

  def relate(self, a, b, kind='parent'):
    PersonRelation.objects.create(person_from=a, person_to=b, relation_type=kind)

  def tree(self, url='/people/tree/', client=None):
    response = (client or self.client).get(url)
    self.assertEqual(response.status_code, 200)
    tree = response.context['tree']
    return json.loads(json.dumps(tree)) if tree else None   # as the browser gets it

  def names(self, tree):
    return sorted(p['short'] for p in tree['people'].values()) if tree else []

  def family(self):
    """Jan + Anna (a couple), their children: Piet (with partner Els and a
    child Kees) and three without a family of their own."""
    jan, anna = self.person('Jan'), self.person('Anna', 'Bake', gender='f')
    self.relate(jan, anna, 'partner')
    piet, els = self.person('Piet', gender='m'), self.person('Els', 'Vos')
    self.relate(piet, els, 'partner')
    kees = self.person('Kees')
    for child in (piet, self.person('Mies'), self.person('Toos'), self.person('Wim')):
      self.relate(jan, child); self.relate(anna, child)
    self.relate(piet, kees); self.relate(els, kees)
    return jan, anna, piet, els, kees

  def block_of(self, tree, pk):
    return next(key for key, members in tree['blocks'].items() if pk in [m['id'] for m in members])

  # --- Who is in it

  def test_family_only_on_the_family_tree(self):
    self.person('Jan')
    self.person('Cornelis', family_connection='possibly_family')
    self.person('Schrijver', 'Auteur', family_connection='outsider')
    self.assertEqual(self.names(self.tree()), ['Jan Coomans'])
    self.assertEqual(self.names(self.tree('/people/tree/possibly-family/')), ['Cornelis Coomans'])

  def test_visitor_sees_only_the_public(self):
    public = self.person('Arij', visibility='p')
    hidden = self.person('Bert')
    self.relate(public, hidden)
    visitor = Client(HTTP_HOST='localhost')
    tree = self.tree(client=visitor)
    self.assertEqual(self.names(tree), ['Arij Coomans'])
    self.assertEqual(tree['edge_people'], {})                     # no line to someone hidden
    html = visitor.get('/people/tree/').content.decode()
    self.assertNotIn('Bert', html)                                  # not disguised: absent
    self.assertNotIn(str(hidden.token), html)

  def test_nobody_visible_empty_state(self):
    self.person('Bert')
    response = Client(HTTP_HOST='localhost').get('/people/tree/')
    self.assertIsNone(response.context['tree'])
    self.assertContains(response, 'list-empty-state')
    self.assertNotContains(response, 'elk.bundled.js')            # nothing to lay out

  def test_private_person_without_link(self):
    other = get_user_model().objects.create(username='other')
    private = Person.objects.create(given_name='Lot', last_name='Coomans', user=other, status='p', visibility='c', private=True)
    data = self.tree()['people'][str(private.pk)]
    self.assertEqual(data['url'], '')                               # name yes, page no (people/privacy.py)
    self.assertEqual(data['portrait'], '')

  # --- What a box shows

  def test_box_birth_name_years_gender_line(self):
    anna = self.person('Anna', 'Bake', married_name='Coomans', gender='f')
    wilma = self.person('Wilma', 'Vos', married_name='Coomans')
    people = self.tree()['people']
    self.assertEqual(people[str(anna.pk)]['short'], 'Anna Bake')     # the birth name
    self.assertEqual(people[str(anna.pk)]['gender'], 'f')
    self.assertEqual(people[str(anna.pk)]['line'], 2)                 # Bake: FAMILIES[1]
    self.assertEqual(people[str(wilma.pk)]['line'], 0)                # married in: other name
    self.assertEqual(people[str(anna.pk)]['url'], anna.page_url_for(self.user))

  # --- The graph

  def test_couple_is_one_block_children_from_between_them(self):
    jan, anna, piet, els, kees = self.family()
    tree = self.tree()
    self.assertEqual(self.block_of(tree, jan.pk), self.block_of(tree, anna.pk))
    self.assertEqual(self.block_of(tree, piet.pk), self.block_of(tree, els.pk))
    self.assertIn([jan.pk, anna.pk], [sorted(c) for c in tree['couples']])

  def test_end_points_stacked_family_kept_in_the_row(self):
    jan, anna, piet, els, kees = self.family()
    tree = self.tree()
    stacks = {key: sorted(m['id'] for m in members) for key, members in tree['blocks'].items() if key.startswith('s')}
    self.assertEqual(len(stacks), 1)                                 # Mies, Toos, Wim
    self.assertEqual(len(next(iter(stacks.values()))), 3)
    self.assertTrue(self.block_of(tree, piet.pk).startswith('b'))    # has a family: not stacked
    self.assertTrue(self.block_of(tree, kees.pk).startswith('b'))    # an only end point: not stacked

  def test_remarried_in_the_middle(self):
    piet, first, second = self.person('Piet'), self.person('Els', 'Vos'), self.person('Ria', 'Kok')
    self.relate(piet, first, 'partner'); self.relate(piet, second, 'partner')
    members = [m['id'] for m in self.tree()['blocks'][self.block_of(self.tree(), piet.pk)]]
    self.assertEqual(members[1], piet.pk)

  def test_every_edge_has_a_port_on_both_ends(self):
    self.family()
    graph = self.tree()['graph']
    ports = {port['id'] for node in graph['children'] for port in node['ports']}
    for edge in graph['edges']:
      self.assertIn(edge['sources'][0], ports)
      self.assertIn(edge['targets'][0], ports)

  def test_queries_dont_grow_with_people(self):
    self.family()
    small = self.count_queries()
    for i in range(20):
      self.person(f'More {i}')
    self.assertEqual(self.count_queries(), small)

  def count_queries(self):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    with CaptureQueriesContext(connection) as queries:
      self.client.get('/people/tree/')
    return len(queries)

  def test_focus_and_menu(self):
    jan = self.person('Jan')
    response = self.client.get(f'/people/tree/?person={jan.token}')
    self.assertContains(response, f'data-focus={jan.token}')
    self.assertContains(self.client.get('/people/'), '/people/tree/')

  # --- For a path between two people (tree.js)

  def test_partner_chain_in_order_lines_between_real_partners(self):
    # Jes - Corry - Bert - Nettie: Corry and Bert both had two partners.
    jes, corry, bert, nettie = self.person('Jes', 'Vos'), self.person('Corry', 'Bake'), self.person('Bert'), self.person('Nettie', 'Kok')
    self.relate(jes, corry, 'partner'); self.relate(corry, bert, 'partner'); self.relate(bert, nettie, 'partner')
    tree = self.tree()
    members = [m['id'] for m in tree['blocks'][self.block_of(tree, bert.pk)]]
    self.assertIn(members, ([jes.pk, corry.pk, bert.pk, nettie.pk], [nettie.pk, bert.pk, corry.pk, jes.pk]))
    self.assertEqual(sorted(map(sorted, tree['couples'])), sorted(sorted(pair) for pair in [(jes.pk, corry.pk), (corry.pk, bert.pk), (bert.pk, nettie.pk)]))

  def test_parent_links_only_between_visible_people(self):
    jan, anna, piet, els, kees = self.family()
    hidden_parent = self.person('Geheim', visibility='q', user=get_user_model().objects.create(username='someone'))
    self.relate(hidden_parent, jan)
    parents = self.tree()['parents']
    self.assertEqual(sorted(parents[str(kees.pk)]), sorted([piet.pk, els.pk]))
    self.assertNotIn(str(jan.pk), parents)                           # the hidden parent isn't there

  def test_path_starts_at_yourself(self):
    me = self.person('Ikke')
    me.related_user = self.user; me.save()
    self.assertEqual(self.client.get('/people/tree/').context['me'], me.pk)
    self.assertEqual(self.client.get('/people/tree/possibly-family/').context['me'], '')   # not in that tree

  def test_more_families_each_their_colour_round_again_after_twelve(self):
    families = ['Coomans', 'Bake', 'Warnaar', 'Courant'] + [f'Familie{i}' for i in range(5, 14)]   # 13
    with self.settings(FAMILIES=families):
      courant, thirteenth = self.person('Marie', 'Courant'), self.person('Jan', 'Familie13')
      response = self.client.get('/people/tree/')
      people = response.context['tree']['people']
      self.assertEqual(people[courant.pk]['line'], 4)
      self.assertEqual(people[thirteenth.pk]['line'], 1)              # 13th: round again
      self.assertEqual(response.context['families'][3], ('Courant', 4))
      self.assertEqual(len(response.context['families']), 13)
      self.assertContains(response, 'family-tree__key--line-4')
