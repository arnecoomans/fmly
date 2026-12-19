from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from content.models import Content
from core.models import Comment, Tag
from events.models import Event
from notes.models import Note
from people.models import Person
from places.models import Place


class ContributionsTests(TestCase):
  """Someone who uses the site (issue #512): their person page says so, with
  what they added - each kind a link to its list narrowed to them
  (?added_by=, core/filters/added_by.py)."""

  def setUp(self):
    User = get_user_model()
    self.owner = User.objects.create(username='beheerder')
    self.anna = User.objects.create(username='anna', first_name='Anna')
    self.viewer = User.objects.create(username='lezer')
    self.viewer.save()
    self.person = Person.objects.create(given_name='Anna', last_name='Jansen', user=self.owner, status='p', visibility='c', related_user=self.anna)
    self.client = Client()
    self.client.force_login(self.viewer)

  def page(self, client=None):
    return (client or self.client).get(self.person.get_absolute_url()).content.decode()

  def add_work(self):
    photo = Content.objects.create(name='Foto van Anna', kind='photo', user=self.anna, status='p', visibility='c')
    Content.objects.create(name='Achterkant', kind='photo', user=self.anna, status='p', visibility='c', parent=photo)   # a part: not counted, as the list
    Content.objects.create(name='Prive', kind='photo', user=self.anna, status='p', visibility='q')                      # private: not for this viewer
    Content.objects.create(name='Van een ander', kind='photo', user=self.owner, status='p', visibility='c')
    Person.objects.create(given_name='Bram', last_name='Jansen', user=self.anna, status='p', visibility='c', family_connection='outsider')
    Event.objects.create(kind='historical', title='Watersnood', year=1953, user=self.anna)
    Comment.objects.create(target=photo, user=self.anna, content='Mooi', status='p', visibility='c')
    Note.objects.create(title='Vraag', user=self.anna, status='p', visibility='c')
    Place.objects.create(name='Zierikzee', user=self.anna)
    return photo

  def test_the_box(self):
    self.add_work()
    page = self.page()
    self.assertIn('Uses this site', page)
    for text in ('1 photo or document', '1 person', '1 event', '1 comment', '1 note', '1 place', 'Zierikzee'):
      self.assertIn(text, page)
    self.assertIn('/content/?added_by=anna', page)
    self.assertIn('kind=all', page)                              # events: every kind, not only historical
    self.assertNotIn('tags', page.split('person-contributions')[1].split('</section>')[0])   # none: not mentioned

  def test_nothing_added_yet(self):
    self.assertIn('Nothing added yet.', self.page())

  def test_not_for_visitors(self):
    self.assertNotIn('person-contributions', self.page(Client()))

  def test_no_account_no_box(self):
    self.person.related_user = None
    self.person.save()
    self.assertNotIn('person-contributions', self.page())

  def test_the_lists_narrowed(self):
    self.add_work()
    content = self.client.get('/content/?added_by=anna')
    self.assertEqual([c.name for c in content.context['content_list']], ['Foto van Anna'])
    self.assertIn('added by Anna Jansen', content.content.decode())   # named as the person they are
    people = self.client.get('/people/?added_by=anna')
    self.assertEqual([p.given_name for p in people.context['person_list']], ['Bram'])   # an outsider too: family or not
    events = self.client.get('/events/?kind=all&added_by=anna').content.decode()
    self.assertIn('Watersnood', events)
    comments = self.client.get('/comments/?added_by=anna')
    self.assertEqual([c.content for c in comments.context['comments']], ['Mooi'])
    notes = self.client.get('/notes/?added_by=anna')
    self.assertEqual([n.title for n in notes.context['notes']], ['Vraag'])

  def test_the_chip_clears_and_search_stays_within(self):
    self.add_work()
    page = self.client.get('/content/?added_by=anna').content.decode()
    self.assertRegex(page, r'filter-chip__clear[^>]*href=/content/')
    self.assertRegex(page, r'<input[^>]*name=added_by[^>]*value=anna|<input[^>]*value=anna[^>]*name=added_by')
    self.assertEqual(len(self.client.get('/content/?added_by=anna&q=Foto').context['content_list']), 1)

  def test_tags_as_chips(self):
    Tag.objects.create(name='Zeeland', user=self.anna, status='p', visibility='c')
    page = self.page()
    self.assertIn('1 tag', page)
    self.assertIn('Zeeland', page)
