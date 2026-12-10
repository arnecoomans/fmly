from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from events.models import Event
from people.models import Person


class SlugTestCase(TestCase):
  def setUp(self):
    self.me = get_user_model().objects.create(username='me')

  def person(self, **names):
    return Person.objects.create(user=self.me, status='p', **names)

  def event(self, kind, person=None, **fields):
    event = Event.objects.create(kind=kind, user=self.me, **fields)
    if person:
      event.people.add(person)
    return event

  def slug(self, person):
    return Person.objects.values_list('slug', flat=True).get(pk=person.pk)


class SlugStandardTests(SlugTestCase):
  """Name and years: given names, married name, last name at birth, then
  born and died (issue #503)."""

  def test_name_and_years(self):
    anna = self.person(given_name='Anna Maria', called_name='Annie', nickname='Oma', married_name='Jansen', last_name='de Vries')
    self.assertEqual(self.slug(anna), 'anna-maria-jansen-de-vries')            # no née, nickname, called name
    self.event('birth', anna, year=1921)
    self.assertEqual(self.slug(anna), 'anna-maria-jansen-de-vries-1921')       # living
    self.event('death', anna, year=2013)
    self.assertEqual(self.slug(anna), 'anna-maria-jansen-de-vries-1921-2013')

  def test_death_year_alone_and_no_year(self):
    hendrik = self.person(given_name='Hendrik', last_name='de Vries')
    self.event('death', hendrik, year=1859)
    self.assertEqual(self.slug(hendrik), 'hendrik-de-vries-1859')
    self.event('birth', hendrik)                                                # a birth without a year
    self.assertEqual(self.slug(hendrik), 'hendrik-de-vries-1859')

  def test_only_a_nickname(self):
    self.assertEqual(self.slug(self.person(nickname='Tante Elsie')), 'tante-elsie')

  def test_the_same_name(self):
    first, second = self.person(given_name='Jan', last_name='Bake'), self.person(given_name='Jan', last_name='Bake')
    self.assertEqual((self.slug(first), self.slug(second)), ('jan-bake', 'jan-bake-2'))
    self.event('birth', second, year=1900)
    self.assertEqual(self.slug(second), 'jan-bake-1900')                        # apart by year now

  def test_a_name_change(self):
    jan = self.person(given_name='Jan', last_name='Bake')
    self.event('birth', jan, year=1900)
    jan.refresh_from_db()
    jan.given_name = 'Johannes'
    jan.save()
    self.assertEqual(self.slug(jan), 'johannes-bake-1900')


class SlugFollowsEventsTests(SlugTestCase):
  """The years move the slug along wherever the birth or death changes."""

  def setUp(self):
    super().setUp()
    self.jan = self.person(given_name='Jan', last_name='Bake')
    self.death = self.event('death', self.jan, year=1950)
    self.assertEqual(self.slug(self.jan), 'jan-bake-1950')

  def test_year_changed(self):
    self.death.year = 1951
    self.death.save()
    self.assertEqual(self.slug(self.jan), 'jan-bake-1951')

  def test_kind_changed(self):
    self.death.kind, self.death.title = 'other', 'Left for Java'
    self.death.save()
    self.assertEqual(self.slug(self.jan), 'jan-bake')                          # a year would pass for -N: not here

  def test_deleted_and_back(self):
    self.death.status = 'x'
    self.death.save()
    self.assertEqual(self.slug(self.jan), 'jan-bake')
    self.death.status = 'p'
    self.death.save()
    self.assertEqual(self.slug(self.jan), 'jan-bake-1950')

  def test_purged(self):
    self.death.delete()
    self.assertEqual(self.slug(self.jan), 'jan-bake')

  def test_people_removed_and_added(self):
    self.death.people.remove(self.jan)
    self.assertEqual(self.slug(self.jan), 'jan-bake')
    self.jan.events.add(self.death)                                             # from the other side
    self.assertEqual(self.slug(self.jan), 'jan-bake-1950')
    self.death.people.clear()
    self.assertEqual(self.slug(self.jan), 'jan-bake')

  def test_other_events_leave_it(self):
    marriage = self.event('marriage', self.jan, year=1930)
    marriage.year = 1931
    marriage.save()
    self.assertEqual(self.slug(self.jan), 'jan-bake-1950')

  def test_the_old_address_redirects(self):
    old = self.jan.get_absolute_url()
    self.death.year = 1951
    self.death.save()
    self.jan.refresh_from_db()
    self.client.force_login(get_user_model().objects.create(username='reader', is_staff=True, is_superuser=True))
    self.assertRedirects(self.client.get(old), self.jan.get_absolute_url(), status_code=301)


class UpdateSlugsCommandTests(SlugTestCase):
  def setUp(self):
    super().setUp()
    self.jan = self.person(given_name='Jan', last_name='Bake')
    self.event('death', self.jan, year=1950)
    Person.objects.filter(pk=self.jan.pk).update(slug='jan-bake-1717-1811')    # as imported
    self.fine = self.person(given_name='Piet', last_name='Bake')

  def run_command(self, *args):
    out = StringIO()
    call_command('update_slugs', *args, stdout=out)
    return out.getvalue()

  def test_dry_run(self):
    out = self.run_command('--dry-run')
    self.assertIn('jan-bake-1717-1811 -> jan-bake-1950', out)
    self.assertIn('1 of 2 slugs would change', out)
    self.assertEqual(self.slug(self.jan), 'jan-bake-1717-1811')

  def test_only_what_changed(self):
    modified = Person.objects.get(pk=self.jan.pk).date_modified
    self.assertIn('1 of 2 slugs updated', self.run_command())
    jan = Person.objects.get(pk=self.jan.pk)
    self.assertEqual((jan.slug, jan.date_modified), ('jan-bake-1950', modified))
    self.assertIn('0 of 2 slugs updated', self.run_command())
