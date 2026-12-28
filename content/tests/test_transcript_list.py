from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from content.models import Content, Transcript
from content.templatetags.content_tags import transcript_snippet


class TranscriptListTests(TestCase):
  """/content/transcripts/ (TranscriptListView): transcripts as visible as
  their item, filtered by language, searched in the text only."""

  def setUp(self):
    self.user = get_user_model().objects.create(username='member')
    self.user.save()
    self.client.force_login(self.user)
    item = lambda name, visibility='c', **fields: Content.objects.create(name=name, kind='document', user=self.user, status='p', visibility=visibility, **fields)
    self.akte = item('Overlijdensakte')
    self.brief = item('Brief aan moeder', description='Over de Herengracht')
    self.open = item('Krantenbericht', visibility='p')
    self.page = item('Pagina 2')
    self.brief.make_parts_of([self.page])
    Transcript.objects.create(content=self.akte, language='fr', text="L'an mil huit cent treize, Leide")
    Transcript.objects.create(content=self.akte, language='nl', kind='translation', text='In het jaar 1813, Leiden')
    Transcript.objects.create(content=self.brief, language='nl', text='Lieve moeder, hier op de Keizersgracht')
    Transcript.objects.create(content=self.open, language='nl', text='Gisteren overleed te Leiden')
    Transcript.objects.create(content=self.page, language='nl', text='Tweede blad van de brief')

  def get(self, query='', client=None):
    return (client or self.client).get('/content/transcripts/' + query)

  def listed(self, query='', client=None):
    return sorted((t.content.name, t.language) for t in self.get(query, client).context['transcripts'])

  def pills(self, query='', client=None):
    return [(code, n) for code, label, n in self.get(query, client).context['languages']]

  def test_all_transcripts_parts_included(self):
    self.assertEqual(len(self.listed()), 5)
    self.assertIn(('Pagina 2', 'nl'), self.listed())

  def test_language_filter(self):
    self.assertEqual(self.listed('?language=fr'), [('Overlijdensakte', 'fr')])
    self.assertEqual(self.pills(), [('nl', 4), ('fr', 1)])

  def test_unknown_language_shows_all(self):
    response = self.get('?language=xx')
    self.assertEqual(response.context['active_language'], '')
    self.assertEqual(len(response.context['transcripts']), 5)

  def test_search_in_the_text_only(self):
    self.assertEqual(self.listed('?q=keizersgracht'), [('Brief aan moeder', 'nl')])
    self.assertEqual(self.listed('?q=herengracht'), [])           # in the description, not a transcript
    self.assertEqual(self.listed('?q=Overlijdensakte'), [])       # the item's name

  def test_search_and_language_combine_and_count_within(self):
    self.assertEqual(dict(self.pills('?q=leide')), {'nl': 2, 'fr': 1})
    self.assertEqual(self.listed('?q=leide&language=fr'), [('Overlijdensakte', 'fr')])
    self.assertEqual(dict(self.pills('?q=keizersgracht')), {'nl': 1})   # French drops out

  def test_as_visible_as_the_item(self):
    visitor = Client(HTTP_HOST='localhost')
    self.assertEqual(self.listed(client=visitor), [('Krantenbericht', 'nl')])
    self.assertEqual(dict(self.pills(client=visitor)), {'nl': 1})

  def test_hit_marked_in_page(self):
    html = self.get('?q=keizersgracht').content.decode()
    self.assertIn('<mark>Keizersgracht</mark>', html)

  def test_in_the_menu(self):
    self.assertIn('/content/transcripts/', self.client.get('/content/').content.decode())


class TranscriptSnippetTests(TestCase):
  """transcript_snippet: one plain line, Markdown's marks gone, escaped,
  the hit marked."""

  def test_markdown_marks_gone(self):
    text = '**Buurt:** S.S.\n\n| Nr. | Naam |\n|---|---|\n| 1 | [Jan](person:abc123) |'
    self.assertEqual(str(transcript_snippet(text)), 'Buurt: S.S. Nr. Naam 1 Jan')

  def test_escaped_once(self):
    self.assertEqual(str(transcript_snippet("'s-Gravenhage <b>")), '&#x27;s-Gravenhage &lt;b&gt;')

  def test_hit_in_context(self):
    text = 'a ' * 200 + 'Leiden' + ' b' * 200
    snippet = str(transcript_snippet(text, 'leiden'))
    self.assertIn('<mark>Leiden</mark>', snippet)
    self.assertTrue(snippet.startswith('…') and snippet.endswith('…'))

  def test_no_hit_shows_the_start(self):
    self.assertEqual(str(transcript_snippet('Lieve moeder', 'xyz')), 'Lieve moeder')
