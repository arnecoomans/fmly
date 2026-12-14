import re
from datetime import datetime

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.utils import timezone

from events.models import Event
from people.models import Person


class PeopleOrderTests(TestCase):
  """The people list by name (default), by when they were added or by
  when they were born (issue #507)."""

  def setUp(self):
    self.user = get_user_model().objects.create(username='lezer')
    self.user.save()
    self.client = Client()
    self.client.force_login(self.user)

    def make(given, last, added, born=None):
      person = Person.objects.create(given_name=given, last_name=last, user=self.user, status='p', visibility='c')
      Person.objects.filter(pk=person.pk).update(date_created=timezone.make_aware(datetime(*added)))
      if born:
        Event.objects.create(kind='birth', year=born, user=self.user).people.set([person])
      return person

    make('Anna', 'Zandstra', (2026, 12, 2), born=1921)
    make('Bram', 'Akkerman', (2026, 11, 5), born=1850)
    make('Cor', 'Molenaar', (2026, 12, 10), born=1799)
    make('Dirk', 'Bakker', (2023, 1, 3))                 # no known birth

  def order(self, query=''):
    html = self.client.get(f'/people/?{query}').content.decode()
    names = [name for name in ('Anna', 'Bram', 'Cor', 'Dirk') if f'{name} ' in html]
    return sorted(names, key=lambda name: html.index(f'{name} ')), html.replace('"', '')

  def test_by_name_by_default(self):
    names, html = self.order()
    self.assertEqual(names, ['Bram', 'Dirk', 'Cor', 'Anna'])          # Akkerman, Bakker, Molenaar, Zandstra
    self.assertIn('id=people-A', html)

  def test_recently_added(self):
    names, html = self.order('order=added')
    self.assertEqual(names, ['Cor', 'Anna', 'Bram', 'Dirk'])
    self.assertIn('id=people-added-2026-12', html)
    self.assertIn('href=#people-added-2023-01', html)                 # the months in the jump bar
    self.assertIn('person-list-group--heading', html)

  def test_born(self):
    names, html = self.order('order=born')
    self.assertEqual(names, ['Cor', 'Bram', 'Anna', 'Dirk'])           # 1799, 1850, 1921, unknown last
    self.assertIn('1700–1799', html)
    self.assertIn('id=people-born-unknown', html)

  def test_an_unknown_order_is_by_name(self):
    names, _html = self.order('order=height')
    self.assertEqual(names, ['Bram', 'Dirk', 'Cor', 'Anna'])

  def test_the_pills_keep_the_filters(self):
    _names, html = self.order('family_connection=&q=a&order=born')
    pills = re.search(r'person-list-sort.*?</nav>', html, re.S).group(0)
    self.assertIn('href=?family_connection=&q=a&order=added', pills)
    self.assertRegex(pills, r'href=\?family_connection=&q=a[ >]')      # by name: no order in the address
    self.assertRegex(pills, r'aria-current=true[^>]*>Born<')
    self.assertIn('name=order type=hidden value=born', html)          # the live search keeps it
    self.assertIn('&order=born', re.search(r'person-list-connections.*?</nav>', html, re.S).group(0))   # and the filter pills

  def test_the_api_keeps_the_order(self):
    response = self.client.get('/api/person/?order=born&family_connection=')
    data = response.json()
    self.assertNotIn('order', str(data.get('errors', {})))
    self.assertIn('born-unknown', str(data))
    fragment = str(data).replace('\\"', '').replace('"', '')
    self.assertIn('person-list-sort', fragment)                       # the pills are in the redrawn bar
    self.assertNotIn('format=', fragment)
