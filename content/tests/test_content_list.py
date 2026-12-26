import json
from datetime import datetime, timezone

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from content.models import Content


class ContentListTests(TestCase):
  """/content/ (ContentListView) and its live search (api/content/)."""

  def setUp(self):
    self.user = get_user_model().objects.create(username='member')
    self.client.force_login(self.user)
    def item(name, year, added, **fields):
      c = Content.objects.create(name=name, year=year, user=self.user, status='p', visibility='c', **fields)
      Content.objects.filter(pk=c.pk).update(date_created=datetime(added, 1, 1, tzinfo=timezone.utc))
      return c
    self.old = item('Krangan 1992', 1992, 2020)
    self.new = item('Postkaart', 2000, 2026)
    self.back = item('Achterkant', None, 2026)
    self.new.make_parts_of([self.back])

  def names(self, query=''):
    return [c.name for c in self.client.get('/content/' + query).context['content_list']]

  def postcard_first(self):
    html = self.client.get('/content/').content.decode()
    return html.index('Postkaart') < html.index('Krangan 1992')

  def test_lists_wholes_only(self):
    self.assertEqual(set(self.names()), {'Krangan 1992', 'Postkaart'})

  def test_search_page_and_api_agree(self):
    self.assertEqual(self.names('?q=krangan'), ['Krangan 1992'])
    data = json.loads(self.client.get('/api/content/', {'q': 'krangan'}).content)
    self.assertEqual(data['count'], 1)
    self.assertIn('Krangan 1992', data['html'])

  def test_remembered_sort_applies(self):
    # Postkaart: from 2000, added 2026. Krangan: from 1992, added 2020.
    self.assertTrue(self.postcard_first())            # recently added (default): Postkaart first
    self.client.post('/ui/sort/', json.dumps({'key': 'content.list', 'value': 'date'}), content_type='application/json')
    self.assertFalse(self.postcard_first())           # chronologically: Krangan (1992) first


class PartsBadgeTests(TestCase):
  """A card for an item with parts gets .content-card--has-parts and a
  count badge (the grid's mark_wholes) - only for parts this viewer may
  see."""

  def setUp(self):
    from django.contrib.auth import get_user_model
    self.user = get_user_model().objects.create(username='member')
    self.other = get_user_model().objects.create(username='other')
    self.client.force_login(self.user)
    make = lambda name, owner, visibility='c': Content.objects.create(name=name, kind='photo', user=owner, status='p', visibility=visibility)
    self.book = make('Boek', self.user)
    self.book.make_parts_of([make('Pagina', self.user)])
    self.loose = make('Losse foto', self.user)
    self.hidden_whole = make('Met geheim deel', self.user)
    self.hidden_whole.make_parts_of([make('Geheim', self.other, visibility='q')])   # private to its owner

  def card_classes(self):
    import re
    html = self.client.get('/content/').content.decode().replace('"', '')
    return {name: classes for classes, name in re.findall(r'<a class=(content-card[^ >]*(?: content-card--[\w-]+)*)[^>]*>.*?content-card__title>([^<]+)<', html, re.S)}

  def test_only_wholes_with_visible_parts_are_marked(self):
    classes = self.card_classes()
    self.assertIn('content-card--has-parts', classes['Boek'])
    self.assertNotIn('content-card--has-parts', classes['Losse foto'])
    self.assertNotIn('content-card--has-parts', classes['Met geheim deel'])

  def test_badge_counts_the_whole_and_its_visible_parts(self):
    html = self.client.get('/content/').content.decode().replace('"', '')
    self.assertEqual(html.count('class=content-card__parts-badge'), 1)   # only Boek
    self.assertRegex(html, r'content-card__parts-badge[^>]*><i class=bi bi-stack></i>2<')

  def test_badge_not_inflated_by_the_viewers_family(self):
    # The visibility filter joins the viewer's family list - a viewer with
    # several family members must not multiply the count.
    from django.contrib.auth import get_user_model
    Preferences = get_user_model().preferences.related.related_model
    preferences = Preferences.objects.create(user=self.user)
    preferences.family.add(self.other, get_user_model().objects.create(username='third'))
    self.book.make_parts_of([*self.book.parts.all(), Content.objects.create(name='Pagina 2', kind='photo', user=self.user, status='p', visibility='f')])
    html = self.client.get('/content/').content.decode().replace('"', '')
    self.assertRegex(html, r'content-card__parts-badge[^>]*><i class=bi bi-stack></i>3<')


class TranscriptBadgeTests(TestCase):
  """The content card's transcript sign (the grid's mark_wholes): own
  transcripts, transcripts on visible pages, incomplete outlined."""

  def setUp(self):
    from django.contrib.auth import get_user_model
    self.user = get_user_model().objects.create(username='member')
    self.other = get_user_model().objects.create(username='other')
    self.client.force_login(self.user)
    make = lambda name, owner=None, visibility='c': Content.objects.create(name=name, kind='document', user=owner or self.user, status='p', visibility=visibility)
    self.letter = make('Brief')
    self.book = make('Boek')
    self.page = make('Bladzijde')
    self.secret_page = make('Geheime bladzijde', owner=self.other, visibility='q')
    self.book.make_parts_of([self.page, self.secret_page])
    self.plain = make('Zonder tekst')

  def transcript(self, item, language='nl', **fields):
    from content.models import Transcript
    return Transcript.objects.create(content=item, language=language, text='tekst', **fields)

  def cards(self):
    import re
    html = self.client.get('/content/').content.decode().replace('"', '')
    return {name: card for card, name in re.findall(r'(<a class=content-card.*?content-card__title>([^<]+)<)', html, re.S)}

  def test_own_transcript_with_languages(self):
    self.transcript(self.letter)
    self.transcript(self.letter, 'en', kind='translation')
    card = self.cards()['Brief']
    self.assertIn('content-card__transcript', card)
    self.assertIn('Transcript: Dutch, English', card)
    self.assertNotIn('content-card__transcript', self.cards()['Zonder tekst'])

  def test_transcribed_pages_count_on_the_whole_hidden_ones_not(self):
    self.transcript(self.page)
    self.transcript(self.secret_page)
    card = self.cards()['Boek']
    self.assertIn('Transcribed on 1 page', card)                            # the hidden page's transcript doesn't count

  def test_incomplete_is_outlined(self):
    self.transcript(self.letter, incomplete=True)
    card = self.cards()['Brief']
    self.assertIn('content-card__transcript is-incomplete', card)
    self.assertIn('(incomplete)', card)

  def test_four_queries_for_the_whole_list(self):
    from django.test import RequestFactory
    from content.templatetags.content_tags import mark_wholes
    request = RequestFactory().get('/')
    request.user = self.user
    items = list(Content.objects.filter(parent__isnull=True))
    # Parts, transcripts, favorites (the heart, core/favorites.py) - and
    # the kinds of the events they document.
    with self.assertNumQueries(4):
      mark_wholes(items, request)


class EventKindOnCardTests(TestCase):
  """The kind of event an item documents, after its type on the card
  (the grid's mark_wholes): "civil record · birth"."""

  def setUp(self):
    from content.models import DocumentContent
    from people.models import Person
    self.user = get_user_model().objects.create(username='member')
    self.other = get_user_model().objects.create(username='other')
    self.client.force_login(self.user)
    self.item = Content.objects.create(name='Akte', kind='document', user=self.user, status='p', visibility='c')
    DocumentContent.objects.update_or_create(content=self.item, defaults={'document_kind': 'civil_record'})
    self.person = Person.objects.create(given_name='Anna', last_name='Jansen', user=self.user, status='p', visibility='c')
    self.hidden = Person.objects.create(given_name='Verborgen', last_name='Jansen', user=self.other, status='p', visibility='q')

  def event(self, kind, person=None):
    from events.models import Event
    event = Event.objects.create(kind=kind, title='' if kind != 'other' else 'Iets', user=self.user)
    event.people.add(person or self.person)
    self.item.events.add(event)
    return event

  def card(self):
    import re
    html = self.client.get('/content/').content.decode().replace('"', '')
    return re.search(r'<a class=content-card.*?</a>', html, re.S).group(0)

  def marks(self):
    """The card's event marks: ([labels], word) - None without any."""
    import re
    html = self.client.get('/content/').content.decode()
    span = re.search(r'class="?content-card__event-kind"?>(.*?)</span>(?=</span>)', html, re.S)
    if not span:
      return None
    labels = [a or b for a, b in re.findall(r'aria-label=(?:"([^"]*)"|([^\s>"]+))', span.group(1))]
    rest = re.sub(r'<span[^>]*content-card__event-symbol.*?(?:</span>|$)', '', span.group(1), flags=re.S)
    return labels, ' '.join(re.sub(r'<[^>]+>', '', rest).replace('·', '').split())

  def test_type_then_symbol_and_word(self):
    self.event('birth')
    self.assertIn('civil record <span class=content-card__event-kind>· ', self.card())
    self.assertNotIn('✱', self.card())                            # the word, not the symbol too
    self.assertEqual(self.marks(), ([], 'birth'))

  def test_no_event_no_mark(self):
    self.assertNotIn('content-card__event-kind', self.card())

  def test_same_kind_twice_shows_once(self):
    self.event('death')
    self.event('death')
    self.assertEqual(self.marks(), ([], 'death'))

  def test_different_kinds_symbols_without_word(self):
    self.event('death')
    self.event('birth')
    self.assertEqual(self.marks(), (['birth', 'death'], ''))   # in Event.Kind's order

  def test_other_historical_residence_symbol_only(self):
    from events.models import Event
    for kind, label in [('other', 'other event'), ('historical', 'historical'), ('residence', 'residence')]:
      with self.subTest(kind=kind):
        Event.objects.filter(content=self.item).delete()
        self.event(kind)
        self.assertEqual(self.marks(), ([label], ''))
        if kind == 'other':
          self.assertIn('bi-calendar-event', self.card())   # not the timelines' dot

  def test_hidden_event_doesnt_count(self):
    self.event('birth')
    self.event('death', person=self.hidden)     # not visible to this viewer
    self.assertEqual(self.marks(), ([], 'birth'))
