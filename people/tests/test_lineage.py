from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from people.lineage import graph
from people.models import Person, PersonRelation


class LineageTestCase(TestCase):
  """A family (issue #506):

      oma ⚭ opa                     great-grandparents
        |                |
      grootvader       oudtante ⚭ aangetrouwd
        |                |
      vader ⚭ moeder   achterneef
        |        |
      ik       zus                  (zus: full sister)
  """

  def setUp(self):
    self.me_user = get_user_model().objects.create(username='ik')
    self.me_user.save()
    self.staff = get_user_model().objects.create(username='staf', is_staff=True, is_superuser=True)
    self.staff.save()
    p = self.person
    self.oma, self.opa = p('Oma', gender='f'), p('Opa', gender='m')
    self.grootvader, self.oudtante = p('Grootvader', gender='m'), p('Oudtante', gender='f')
    self.aangetrouwd = p('Aangetrouwd', gender='m')
    self.vader, self.moeder = p('Vader', gender='m'), p('Moeder', gender='f')
    self.achterneef = p('Achterneef', gender='m')
    self.ik = p('Ik', related_user=self.me_user)
    self.zus = p('Zus', gender='f')
    self.outsider = p('Buiten')
    self.partner(self.oma, self.opa)
    self.partner(self.oudtante, self.aangetrouwd)
    self.partner(self.vader, self.moeder)
    for parent, child in [
      (self.oma, self.grootvader), (self.opa, self.grootvader), (self.oma, self.oudtante), (self.opa, self.oudtante),
      (self.grootvader, self.vader), (self.oudtante, self.achterneef),
      (self.vader, self.ik), (self.moeder, self.ik), (self.vader, self.zus), (self.moeder, self.zus),
    ]:
      PersonRelation.objects.create(person_from=parent, person_to=child, relation_type='parent')

  def person(self, given, **fields):
    fields.setdefault('status', 'p')
    fields.setdefault('visibility', 'c')
    return Person.objects.create(given_name=given, last_name='Bake', user=self.staff, **fields)

  def partner(self, a, b):
    PersonRelation.objects.create(person_from=a, person_to=b, relation_type='partner')

  def names(self, rows):
    return [(row['person'].given_name, row['word'] and str(row['word'])) for row in rows]

  def line(self, person):
    return person.line_to(self.ik)

  def client_for(self, user):
    client = Client()
    client.force_login(user)
    return client


class LineTests(LineageTestCase):
  def test_an_ancestor_your_line(self):
    line = self.line(self.oma)
    self.assertTrue(line['direct'])
    self.assertEqual(self.names(line['steps']), [
      ('Oma', 'great-grandmother'), ('Grootvader', 'grandfather'), ('Vader', 'father'), ('Ik', None),
    ])

  def test_a_descendant_your_line_from_you(self):
    line = self.ik.line_to(self.oma)                                             # seen from oma
    self.assertTrue(line['direct'])
    self.assertEqual([row['person'] for row in line['steps']], [self.oma, self.grootvader, self.vader, self.ik])

  def test_a_sister_via_both_parents(self):
    line = self.line(self.zus)
    self.assertFalse(line['direct'])
    self.assertEqual(self.names(line['top']), [('Vader', 'father'), ('Moeder', 'mother')])
    self.assertEqual(self.names(line['theirs']), [('Zus', 'sister')])
    self.assertEqual(self.names(line['yours']), [('Ik', None)])

  def test_a_cousin_two_branches_down(self):
    line = self.line(self.achterneef)
    self.assertEqual(self.names(line['top']), [('Oma', 'great-grandmother'), ('Opa', 'great-grandfather')])
    self.assertEqual(self.names(line['theirs']), [('Oudtante', None), ('Achterneef', None)])
    self.assertEqual(self.names(line['yours']), [('Grootvader', 'grandfather'), ('Vader', 'father'), ('Ik', None)])

  def test_married_in_at_the_end_of_their_side(self):
    line = self.line(self.aangetrouwd)
    self.assertFalse(line['direct'])
    self.assertEqual([row['person'] for row in line['theirs']], [self.oudtante, self.aangetrouwd])
    self.assertEqual([row['married_in'] for row in line['theirs']], [False, True])

  def test_married_to_an_ancestor(self):
    stiefoma = self.person('Stiefoma', gender='f')
    self.partner(stiefoma, self.grootvader)
    line = self.line(stiefoma)
    self.assertFalse(line['direct'])                                             # not in your line
    self.assertEqual([row['person'] for row in line['top']], [self.grootvader])
    self.assertEqual([(row['person'], row['married_in']) for row in line['theirs']], [(stiefoma, True)])
    self.assertEqual([row['person'] for row in line['yours']], [self.vader, self.ik])

  def test_family_only(self):
    for connection in ('outsider', 'possibly_family'):
      Person.objects.filter(pk=self.achterneef.pk).update(family_connection=connection)
      self.assertIsNone(Person.objects.get(pk=self.achterneef.pk).line_to(self.ik))

  def test_unrelated_and_yourself(self):
    self.assertIsNone(self.line(self.outsider))
    self.assertIsNone(self.ik.line_to(self.ik))

  def test_a_deleted_person_breaks_the_line(self):
    Person.objects.filter(pk=self.grootvader.pk).update(status='x')
    self.assertIsNone(self.line(self.oma))                                       # the only way down went through him
    self.assertIsNone(self.oma.relationship_to(self.ik))

  def test_deep(self):
    # No depth limit: ten generations up.
    top = self.oma
    for n in range(8):
      parent = self.person(f'Voorouder{n}')
      PersonRelation.objects.create(person_from=parent, person_to=top, relation_type='parent')
      top = parent
    steps = self.line(top)['steps']
    self.assertEqual(len(steps), 12)
    self.assertIsNone(steps[0]['word'])                                          # no word that far up
    self.assertIsNone(top.relationship_to(self.ik))

  def test_in_lineage(self):
    # Ancestors and descendants of the viewer - whoever's page it is.
    self.assertEqual(self.zus.in_lineage(self.ik), {self.vader.pk, self.moeder.pk, self.grootvader.pk, self.oma.pk, self.opa.pk})
    self.assertEqual(self.zus.in_lineage(None), set())


class LabelTests(LineageTestCase):
  """relationship_to on the graph: the words unchanged."""

  def test_words(self):
    for person, word in [
      (self.vader, 'Your father'), (self.zus, 'Your sister'), (self.grootvader, 'Your grandfather'),
      (self.oma, 'Your great-grandmother'), (self.moeder, 'Your mother'), (self.ik, 'You'),
    ]:
      self.assertEqual(str(person.relationship_to(self.ik)), word)
    self.assertIsNone(self.achterneef.relationship_to(self.ik))                 # second cousin-ish: no word
    self.assertIsNone(self.outsider.relationship_to(self.ik))

  def test_partner(self):
    self.assertEqual(str(self.moeder.relationship_to(self.vader)), 'Your partner')

  def test_one_query(self):
    with self.assertNumQueries(1):
      self.oma.relationship_to(self.ik)

  def test_graph_drops_the_deleted(self):
    Person.objects.filter(pk=self.vader.pk).update(status='x')
    self.assertNotIn(self.vader.pk, graph().parents[self.ik.pk])


class PageTests(LineageTestCase):
  def html(self, person, user=None):
    response = self.client_for(user or self.me_user).get(f'/api/person/{person.token}/get_line_to_user/')
    return response.json()

  def test_through_the_api(self):
    data = self.html(self.oma)
    field = data['fields']['get_line_to_user']
    self.assertIn('person-line', str(field))
    self.assertIn('Grootvader', str(field))
    self.assertNotIn('Grootvader', str(data).split('person-line')[0])          # the raw value: a count, never names

  def test_born_and_died_as_title(self):
    from events.models import Event
    birth = Event.objects.create(kind='birth', year=1836, user=self.staff, status='p')
    birth.people.add(self.oma)
    death = Event.objects.create(kind='death', year=1917, user=self.staff, status='p')
    death.people.add(self.oma)
    field = str(self.html(self.oma)['fields']['get_line_to_user']).replace('"', '')
    self.assertIn('title=1836 – 1917', field.replace("'", ''))
    field = str(self.html(self.achterneef)['fields']['get_line_to_user']).replace('"', '')
    self.assertIn('title=1836 – 1917', field.replace("'", ''))                     # at the top of how you're related too
    Person.objects.filter(pk=self.oma.pk).update(visibility='q')
    self.assertNotIn('1836', str(self.html(self.achterneef)['fields']['get_line_to_user']))   # not seen by name: no years

  def test_not_seen_by_name_as_initials(self):
    Person.objects.filter(pk=self.grootvader.pk).update(visibility='q')
    field = str(self.html(self.oma)['fields']['get_line_to_user'])
    self.assertNotIn('Grootvader', field)
    self.assertIn('G…', field)
    self.assertNotIn(self.grootvader.token, field)                             # no link

  def test_a_concept_as_initials(self):
    Person.objects.filter(pk=self.grootvader.pk).update(status='c')
    field = str(self.html(self.oma)['fields']['get_line_to_user'])
    self.assertNotIn('Grootvader', field)

  def test_private_named_not_linked(self):
    Person.objects.filter(pk=self.grootvader.pk).update(private=True)
    field = str(self.html(self.oma)['fields']['get_line_to_user'])
    self.assertIn('Grootvader', field)
    self.assertNotIn(self.grootvader.token, field)

  def test_no_linked_person_nothing(self):
    self.assertNotIn('person-line', str(self.html(self.oma, self.staff)['fields']['get_line_to_user']))

  def test_how_youre_related(self):
    field = str(self.html(self.achterneef)['fields']['get_line_to_user'])
    self.assertIn('person-line--related', field)
    self.assertIn('<details', field)                                             # folded until asked for
    self.assertIn('Oudtante', field)

  def test_the_rows_in_your_line(self):
    html = self.client_for(self.me_user).get(f'/api/person/{self.oma.token}/get_relationships/').json()
    field = str(html['fields']['get_relationships'])
    self.assertEqual(field.count('person-row--line'), 2)                         # opa and grootvader, not oudtante
    self.assertEqual(field.count('person-row__line'), 2)                         # the chain in each role pill
