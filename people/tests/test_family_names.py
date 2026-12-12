from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from people.models import Person


class FamilyNameTests(TestCase):
  """Browsing by family name (issue #504): the names on a person's page
  lead to everyone born or married with that name."""

  def setUp(self):
    self.user = get_user_model().objects.create(username='lezer')
    self.user.save()
    self.client = Client()
    self.client.force_login(self.user)
    make = lambda given, **names: Person.objects.create(given_name=given, user=self.user, status='p', visibility='c', **names)
    self.corry = make('Corry', last_name='Bake', married_name='Coomans')
    self.eric = make('Eric', last_name='Coomans')
    self.willem = make('Willem', last_name='bake')                                  # case
    self.albertina = make('Albertina', last_name='de Rochemont')
    self.author = make('Auteur', last_name='Bake', family_connection='outsider')
    self.hidden = Person.objects.create(given_name='Verborgen', last_name='Bake', user=get_user_model().objects.create(username='ander'), status='p', visibility='q')

  def names(self, query):
    html = self.client.get(f'/people/?{query}').content.decode()
    return {p.given_name for p in (self.corry, self.eric, self.willem, self.albertina, self.author, self.hidden) if p.given_name in html}

  def test_last_or_married_name(self):
    self.assertEqual(self.names('family_name=Bake'), {'Corry', 'Willem', 'Auteur'})   # all connections, not the hidden one
    self.assertEqual(self.names('family_name=Coomans'), {'Corry', 'Eric'})           # married into it, born with it

  def test_exact_with_a_prefix(self):
    self.assertEqual(self.names('family_name=Rochemont'), set())
    self.assertEqual(self.names('family_name=de%20Rochemont'), {'Albertina'})

  def test_the_pills_narrow_it(self):
    self.assertEqual(self.names('family_name=Bake&family_connection=family'), {'Corry', 'Willem'})

  def test_the_chip(self):
    html = self.client.get('/people/?family_name=Bake&q=Corry').content.decode().replace('"', '')
    self.assertIn('named Bake', html)
    self.assertIn('href=?q=Corry', html)                                             # × keeps the search
    self.assertIn('name=family_name type=hidden value=Bake', html)                   # the live search stays within it

  def test_the_api(self):
    data = self.client.get('/api/person/?family_name=Bake&family_connection=').json()
    self.assertNotIn('family_name', str(data.get('errors', {})))

  def test_the_families_as_pills(self):
    from django.test import override_settings
    with override_settings(FAMILIES=['Coomans', 'Bake']):
      html = self.client.get('/people/').content.decode()
      self.assertIn('?family_name=Coomans', html)
      self.assertIn('person-list-families', html)
      html = self.client.get('/people/?family_name=bake').content.decode().replace('"', '')
      self.assertRegex(html, r'<a[^>]*aria-current=page[^>]*href=/people/><i[^>]*></i> Bake</a>')   # shown, matched in any case: back to everyone
    with override_settings(FAMILIES=[]):
      self.assertNotIn('person-list-families', self.client.get('/people/').content.decode())

  def test_links_on_the_page(self):
    html = self.client.get(self.corry.get_absolute_url(), follow=True).content.decode()
    self.assertIn('/people/?family_name=Coomans', html)
    self.assertIn('/people/?family_name=Bake', html)
    self.assertIn('person-name__family', html)
    # In edit mode too - only the pencil opens the form.
    from django.contrib.auth.models import Permission
    self.user.user_permissions.add(Permission.objects.get(codename='change_person'))
    self.user.save()
    self.client.post('/ui/edit/', {'on': '1', 'next': '/'})
    html = self.client.get(self.corry.get_absolute_url(), follow=True).content.decode()
    self.assertIn('data-cmnsd-edit-open', html)
    self.assertIn('/people/?family_name=Coomans', html)


class RelatedFamilyNameTests(TestCase):
  """Names that hold the one browsed - de Menthon Bake under Bake -
  suggested, not merged; at most five, then a search."""

  def setUp(self):
    self.user = get_user_model().objects.create(username='lezer')
    self.user.save()
    self.client = Client()
    self.client.force_login(self.user)
    self.make = lambda given, **names: Person.objects.create(given_name=given, user=self.user, status='p', visibility='c', **names)

  def related(self, name='Bake'):
    response = self.client.get(f'/people/?family_name={name}')
    return response.context['related_names'], response.context['related_more']

  def test_names_that_hold_it(self):
    self.make('Jan', last_name='Bake')
    self.make('Piet', last_name='de Menthon Bake')
    self.make('Kees', last_name='de Menthon Bake')
    self.make('Anna', married_name='van der Wall Bake', last_name='Smit')
    self.make('Joop', last_name='Smit')
    names, more = self.related()
    self.assertEqual(names, [('de Menthon Bake', 2), ('van der Wall Bake', 1)])      # most first, not Bake itself
    self.assertFalse(more)
    html = self.client.get('/people/?family_name=Bake').content.decode()
    self.assertNotIn('Piet', html)                                                     # suggested, not in the list
    self.assertIn('?family_name=de%20Menthon%20Bake', html)
    self.assertIn('?q=Bake&family_connection=', html.replace('&amp;', '&'))           # and the search

  def test_at_most_five(self):
    for n, prefix in enumerate(('a', 'b', 'c', 'd', 'e', 'f')):
      self.make(f'P{n}', last_name=f'{prefix} Vries')
    names, more = self.related('Vries')
    self.assertEqual(len(names), 5)
    self.assertTrue(more)

  def test_as_far_as_the_viewer_may_see(self):
    Person.objects.create(given_name='Verborgen', last_name='de Menthon Bake', user=get_user_model().objects.create(username='ander'), status='p', visibility='q')
    self.assertEqual(self.related(), ([], False))

