import json

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase

from core.models import Tag
from events.models import Event


class EventTagsTests(TestCase):
  """Tags on events (issue #505): edited on the event's page as on an item
  or a person, shown as far as the viewer may see them, on the tag's page,
  and counted in housekeeping."""

  def setUp(self):
    self.editor = get_user_model().objects.create(username='redacteur')
    for codename in ('change_event', 'add_tag'):
      self.editor.user_permissions.add(Permission.objects.get(codename=codename))
    self.editor.save()
    self.client = Client()
    self.client.force_login(self.editor)
    self.client.post('/ui/edit/', {'on': '1', 'next': '/'})
    self.event = Event.objects.create(kind='historical', title='Repatriëring per Sibajak', year=1950, user=self.editor, status='p')
    self.tag = Tag.objects.create(name='Repatriëring', user=self.editor, status='p', visibility='c')

  def link(self, **data):
    return self.client.post(f'/api/event/{self.event.token}/link/', json.dumps({'relation': 'tags', **data}), content_type='application/json')

  def test_link_create_and_unlink(self):
    response = self.link(token=self.tag.token)
    self.assertEqual(response.status_code, 200)
    self.assertIn('Repatriëring', response.json()['html'])
    self.assertEqual(list(self.event.tags.all()), [self.tag])
    self.assertEqual(self.link(name='Sibajak').status_code, 200)                       # a new tag, made right there
    self.assertTrue(self.event.tags.filter(name='Sibajak').exists())
    response = self.client.post(f'/api/event/{self.event.token}/unlink/', json.dumps({'relation': 'tags', 'token': self.tag.token}), content_type='application/json')
    self.assertEqual(response.status_code, 200)
    self.assertFalse(self.event.tags.filter(pk=self.tag.pk).exists())

  def test_on_the_page(self):
    hidden = Tag.objects.create(name='Geheim', user=get_user_model().objects.create(username='ander'), status='p', visibility='q')
    self.event.tags.add(self.tag, hidden)
    html = self.client.get(self.event.get_absolute_url()).content.decode().replace('"', '')
    self.assertIn('id=event-tags', html)
    self.assertIn('Repatriëring', html)
    self.assertNotIn('Geheim', html)                                                     # as far as the viewer may see
    self.assertIn('data-cmnsd-picker=tag', html)                                         # edit mode: the picker

  def test_on_the_tags_page(self):
    self.event.tags.add(self.tag)
    html = self.client.get(self.tag.get_absolute_url(), follow=True).content.decode()
    self.assertIn('Repatriëring per Sibajak', html)
    self.assertIn('1 event', html)

  def test_named_away_from_its_people(self):
    from people.models import Person
    birth = Event.objects.create(kind='birth', year=1857, user=self.editor, status='p')
    birth.people.add(Person.objects.create(given_name='Johanna', last_name='Deeders', user=self.editor, status='p', visibility='c'))
    hidden = Person.objects.create(given_name='Verborgen', last_name='Persoon', user=get_user_model().objects.create(username='derde'), status='p', visibility='q')
    birth.tags.add(self.tag)
    html = self.client.get(self.tag.get_absolute_url(), follow=True).content.decode()
    self.assertIn('Johanna Deeders', html)                                               # whose birth
    birth.people.add(hidden)
    html = self.client.get(self.tag.get_absolute_url(), follow=True).content.decode()
    self.assertNotIn('Verborgen', html)                                                  # a hidden one as initials

  def test_counted(self):
    from core.tags import attach_content_counts, tag_overview
    from django.test import RequestFactory
    self.event.tags.add(self.tag)
    request = RequestFactory().get('/')
    request.user = self.editor
    tag = attach_content_counts([self.tag], request)[0]
    self.assertEqual((tag.event_count, tag.count), (1, 1))
    groups, loose = tag_overview(request)
    self.assertIn(self.tag, loose)                                                      # on /tags/: not empty
    html = self.client.get(self.event.get_absolute_url()).content.decode()
    self.assertIn('1 event', html)                                                       # the chip's tooltip

  def test_in_event_lists(self):
    hidden = Tag.objects.create(name='Geheim', user=get_user_model().objects.create(username='vierde'), status='p', visibility='q')
    self.event.tags.add(self.tag, hidden)
    html = self.client.get('/events/?kind=all').content.decode()
    self.assertIn('event__tags', html)
    self.assertIn(self.tag.get_absolute_url(), html)
    self.assertNotIn('Geheim', html)                                                    # as far as the viewer may see

  def test_one_batch_for_a_list(self):
    from core.tags import attach_event_tags
    from django.test import RequestFactory
    events = [self.event] + [Event.objects.create(kind='historical', title=f'Gebeurtenis {n}', year=1950, user=self.editor, status='p') for n in range(5)]
    for event in events:
      event.tags.add(self.tag)
    request = RequestFactory().get('/')
    request.user = self.editor
    with self.assertNumQueries(2):
      attach_event_tags(events, request)
    self.assertTrue(all(event.listed_tags == [self.tag] for event in events))

  def test_housekeeping(self):
    from dashboard import housekeeping
    self.assertIn(self.tag, housekeeping.unused_tags())
    self.event.tags.add(self.tag)
    self.assertNotIn(self.tag, housekeeping.unused_tags())                              # carried by an event: used
    Tag.objects.filter(pk=self.tag.pk).update(status='x')
    item = housekeeping.attach_consequences([Tag.objects.get(pk=self.tag.pk)])[0]
    self.assertIn('on 1 event', str(item.purge_summary))
    self.assertIn(self.event, [obj for _label, rows, _more in item.purge_related for _text, obj in rows])
