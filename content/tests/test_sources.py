from django.contrib.auth import get_user_model
from django.test import RequestFactory

from content.models import Content
from content.sources import same_source, source_url

from .test_models import ContentTestCase

PAGE = 'https://archive.example/search?q=name&collection=Some+records'


class SameSourceTests(ContentTestCase):
  """Items from exactly the same source (issue #510): a link from an item's
  page to the content list narrowed to its source."""

  def setUp(self):
    super().setUp()
    self.user.save()
    self.client.force_login(self.user)

  def item(self, name, source=PAGE, **fields):
    return self.make(**{'name': name, 'kind': Content.Kind.DOCUMENT, 'status': 'p', 'visibility': 'c', 'source': source, **fields})

  def request(self):
    request = RequestFactory().get('/')
    request.user = self.user
    return request

  def test_which(self):
    first, second = self.item('Eerste'), self.item('Tweede')
    self.item('Andere bron', source=PAGE + '&page=2')                 # exact only: no guessing
    part = self.item('Achterkant', parent=first)                      # a part: not in the list
    other = get_user_model().objects.create(username='other')
    hidden = Content.objects.create(name='Verborgen', kind='document', status='p', visibility='q', source=PAGE, user=other)   # someone else's private item
    self.assertEqual(set(same_source(first, self.request())), {second})
    self.assertEqual(set(same_source(part, self.request())), {second})   # nor its own whole
    self.assertNotIn(hidden, same_source(first, self.request()))
    self.assertIsNone(same_source(self.item('Zonder', source=''), self.request()))

  def test_the_link_on_the_item_page(self):
    first = self.item('Eerste')
    self.item('Tweede')
    self.item('Derde', source='Brief van oom')
    page = self.client.get(first.get_absolute_url()).content.decode()
    self.assertIn('1 more from this source', page)
    self.assertIn(source_url(PAGE), page.replace('&amp;', '&'))

  def test_no_link_when_alone(self):
    alone = self.item('Alleen')
    self.assertNotIn('more from this source', self.client.get(alone.get_absolute_url()).content.decode())

  def test_the_list_narrowed_to_it(self):
    self.item('Eerste'), self.item('Tweede')
    self.item('Andere', source='Brief van oom')
    response = self.client.get(source_url(PAGE))
    self.assertEqual({c.name for c in response.context['content_list']}, {'Eerste', 'Tweede'})
    page = response.content.decode()
    self.assertIn('source-filter', page)
    self.assertRegex(page, r'<input[^>]*name=source')                 # a search stays within it
    response = self.client.get(source_url(PAGE) + '&q=Tweede')
    self.assertEqual([c.name for c in response.context['content_list']], ['Tweede'])

  def test_a_text_source(self):
    self.item('Eerste', source='Brief van oom'), self.item('Tweede', source='Brief van oom')
    response = self.client.get(source_url('Brief van oom'))
    self.assertEqual(len(list(response.context['content_list'])), 2)
    self.assertNotRegex(response.content.decode(), r'source-filter__source[^>]*href')   # not a link

  def test_the_api_filters_too(self):
    self.item('Eerste'), self.item('Andere', source='Brief van oom')
    data = self.client.get('/api/content/', {'source': PAGE}).json()
    self.assertEqual(data['count'], 1)
