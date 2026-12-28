from django.contrib.auth import get_user_model
from django.test import TestCase

from people.models import Person, PersonRelation


class FamilyConnectionTests(TestCase):
  """Person.family_connection: family (default) / possibly_family / outsider."""

  def setUp(self):
    self.user = get_user_model().objects.create(username='member')
    self.client.force_login(self.user)
    make = lambda name, connection: Person.objects.create(
      given_name=name, user=self.user, status='p', visibility='c', family_connection=connection)
    self.eric = make('Eric', 'family')
    self.cornelis = make('Cornelis', 'possibly_family')
    self.author = make('Schrijver', 'outsider')

  def listed(self, query=''):
    return {p.given_name for p in self.client.get('/people/' + query).context['person_list']}

  def test_list_shows_family_by_default(self):
    self.assertEqual(self.listed(), {'Eric'})

  def test_filters(self):
    self.assertEqual(self.listed('?family_connection=possibly_family'), {'Cornelis'})
    self.assertEqual(self.listed('?family_connection=outsider'), {'Schrijver'})
    self.assertEqual(self.listed('?family_connection='), {'Eric', 'Cornelis', 'Schrijver'})

  def test_live_search_keeps_the_filter(self):
    # The search form sends family_connection along to the list API.
    data = self.client.get('/api/person/', {'q': 'e', 'family_connection': 'outsider'}).json()
    self.assertEqual(data['count'], 1)
    self.assertIn(self.author.get_absolute_url(), data['html'])   # (the name itself is split by search highlighting)

  def test_unknown_value_is_reported_not_silently_empty(self):
    data = self.client.get('/api/person/', {'family_connection': 'cousins'}).json()
    self.assertEqual(data['errors'], {'invalid_filters': ['family_connection']})
    self.assertEqual(data['count'], 3)   # ignored, not "nobody"

  def test_outsiders_in_the_more_menu(self):
    html = self.client.get('/people/').content.decode().replace('&amp;', '&')
    self.assertIn('/people/?family_connection=outsider', html)               # the More menu's "Outsiders"
    response = self.client.get('/people/?family_connection=outsider')
    self.assertIn(self.author.get_absolute_url(), response.content.decode())

  def test_person_page_labels(self):
    self.assertNotIn('person-connection-pill', self.client.get(self.eric.get_absolute_url()).content.decode())
    self.assertContains(self.client.get(self.cornelis.get_absolute_url()), 'Possibly family')
    self.assertContains(self.client.get(self.author.get_absolute_url()), 'Outsider')

  def test_outsider_has_no_relationships_section(self):
    PersonRelation.objects.create(person_from=self.eric, person_to=self.cornelis, relation_type=PersonRelation.RelationType.PARENT)
    self.assertContains(self.client.get(self.cornelis.get_absolute_url()), 'Relationships')
    self.assertNotContains(self.client.get(self.author.get_absolute_url()), 'Relationships')


class EmptyGroupTests(TestCase):
  """/people/ without a chosen group opens on the first of family,
  possibly family, outsiders with someone to see - and a group without
  anyone loses its link (not "all", not the one asked for)."""

  def setUp(self):
    self.user = get_user_model().objects.create(username='member')

  def make(self, name, connection, visibility='p'):
    return Person.objects.create(given_name=name, user=self.user, status='p', visibility=visibility, family_connection=connection)

  def page(self, query=''):
    response = self.client.get('/people/' + query)
    return (
      response.context['active_connection'],
      {p.given_name for p in response.context['person_list']},
      [value for value, label in response.context['connection_filters']],
      response.content.decode().replace('"', ''),
    )

  def test_empty_family_falls_through_to_possibly_family(self):
    self.make('Verborgen', 'family', visibility='c')          # family, but not for a visitor
    self.make('Cornelis', 'possibly_family')
    self.make('Schrijver', 'outsider')
    active, listed, links, html = self.page()
    self.assertEqual((active, listed), ('possibly_family', {'Cornelis'}))
    self.assertEqual(links, ['possibly_family', 'outsider', ''])   # no family link
    self.assertIn('name=family_connection type=hidden value=possibly_family', html)   # live search stays in it

  def test_then_outsiders(self):
    self.make('Schrijver', 'outsider')
    active, listed, links, _ = self.page()
    self.assertEqual((active, listed, links), ('outsider', {'Schrijver'}, ['outsider', '']))

  def test_family_first_when_it_has_someone(self):
    self.make('Eric', 'family')
    self.make('Cornelis', 'possibly_family')
    active, listed, links, _ = self.page()
    self.assertEqual((active, listed, links), ('family', {'Eric'}, ['family', 'possibly_family', '']))

  def test_nobody_to_see_stays_as_it_was(self):
    self.make('Verborgen', 'family', visibility='c')
    active, listed, links, _ = self.page()
    self.assertEqual((active, listed, links), ('family', set(), ['family', '']))   # its own link kept: where you are

  def test_a_chosen_group_is_kept_even_empty(self):
    self.make('Cornelis', 'possibly_family')
    active, listed, links, _ = self.page('?family_connection=family')
    self.assertEqual((active, listed, links), ('family', set(), ['family', 'possibly_family', '']))

  def test_a_family_name_still_shows_everyone(self):
    self.make('Cornelis', 'possibly_family')
    active, _, _, _ = self.page('?family_name=Jansen')
    self.assertEqual(active, '')

  def test_signed_in_the_same_rule(self):
    self.client.force_login(self.user)
    self.make('Cornelis', 'possibly_family', visibility='c')
    self.assertEqual(self.page()[0], 'possibly_family')

  def test_a_family_without_anyone_to_see_loses_its_pill(self):
    from django.test import override_settings
    Person.objects.create(given_name='Arij', last_name='Coomans', user=self.user, status='p', visibility='p', family_connection='possibly_family')
    Person.objects.create(given_name='Verborgen', last_name='Bake', user=self.user, status='p', visibility='c')
    with override_settings(FAMILIES=['Coomans', 'Bake']):
      families = lambda query='': [name for name, active in self.client.get('/people/' + query).context['families']]
      self.assertEqual(families(), ['Coomans'])                              # no Bake to see, signed out
      self.assertEqual(families('?family_name=Bake'), ['Coomans', 'Bake'])   # the one shown keeps its pill
      self.client.force_login(self.user)
      self.assertEqual(families(), ['Coomans', 'Bake'])
