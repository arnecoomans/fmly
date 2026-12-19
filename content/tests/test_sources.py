from django.contrib.auth import get_user_model
from django.test import RequestFactory

from content.models import Content
from cmnsd.edit.mode import SESSION_KEY
from content.sources import same_source, source_name, source_url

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


class SourceNameTests(ContentTestCase):
  """A web address read as the name of its site outside edit mode (issue
  #511) - a list by hand, the host itself when it isn't on it."""

  DELPHER = 'https://www.delpher.nl/nl/kranten/view?query=x&identifier=ddd:1'

  def test_names(self):
    self.assertEqual(source_name(self.DELPHER), 'Delpher')
    self.assertEqual(source_name('https://geheugen.delpher.nl/x'), 'Delpher')                 # a subdomain finds its parent
    self.assertEqual(source_name('https://stadsarchief.rotterdam.nl/personen'), 'Stadsarchief Rotterdam')
    self.assertEqual(source_name('http://WWW.Nationaalarchief.NL/x'), 'Nationaal Archief')
    self.assertEqual(source_name('https://www.example.com/page'), 'example.com')             # not on the list: the host
    self.assertEqual(source_name('Brief van oom'), 'Brief van oom')                         # text as it is
    self.assertEqual(source_name(''), '')

  def item(self, source):
    self.user.is_superuser = True
    self.user.save()
    self.client.force_login(self.user)
    return self.make(name='Krantenbericht', kind=Content.Kind.DOCUMENT, status='p', visibility='c', source=source)

  def test_on_the_item_page(self):
    item = self.item(self.DELPHER)
    page = self.client.get(item.get_absolute_url()).content.decode().replace('&amp;', '&')
    self.assertRegex(page, r'content-detail__source[^>]*><a[^>]*>Delpher</a>')
    self.assertIn(f'title={self.DELPHER}', page.replace('"', ''))                           # the address on hover

  def test_the_address_in_edit_mode(self):
    item = self.item(self.DELPHER)
    session = self.client.session
    session[SESSION_KEY] = True
    session.save()
    page = self.client.get(item.get_absolute_url()).content.decode().replace('&amp;', '&')
    self.assertNotRegex(page, r'>Delpher</a>')
    self.assertIn('www.delpher.nl/nl/kranten/view', page)

  def test_the_chip_on_the_list(self):
    self.item(self.DELPHER)
    page = self.client.get(source_url(self.DELPHER)).content.decode()
    self.assertRegex(page, r'source-filter__source[^>]*>Delpher<')
