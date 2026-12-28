from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import override_settings, Client, RequestFactory, TestCase

from events.models import Event
from people.models import Person

from . import blocks


class DashboardTestCase(TestCase):
  def setUp(self):
    self.editor = self.user('editor', 'add_content', 'change_content', 'change_person', 'add_person', 'add_note')
    self.reader = self.user('reader')

  def user(self, name, *perms):
    user = get_user_model().objects.create(username=name)
    for perm in perms:
      user.user_permissions.add(Permission.objects.get(codename=perm))
    user.save()
    return user

  def request(self, user):
    request = RequestFactory().get('/')
    request.user = user
    return request

  def person(self, given, **fields):
    fields.setdefault('visibility', 'c')
    return Person.objects.create(given_name=given, user=self.editor, status='p', **fields)

  def event(self, kind, people, day, year):
    event = Event.objects.create(kind=kind, year=year, month=day.month, day=day.day, user=self.editor)
    event.people.set(people)
    return event


class OnThisDayTests(DashboardTestCase):
  """What happened on today's date - a living person's birthday for a
  signed-in viewer, signed out only births of the dead; the coming week
  on a day without any."""

  def test_today(self):
    today = date(2026, 10, 3)
    deceased, living = self.person('Willem'), self.person('Levend')
    self.event('death', [deceased], date(1932, 10, 6), 1932)
    born = self.event('birth', [deceased], today, 1884)
    self.event('birth', [living], today, 1990)
    married = self.event('marriage', [deceased, living], today, 1909)
    events, week = blocks.on_this_day(self.request(self.reader), today)
    living_birth = Event.objects.get(kind='birth', people=living)
    self.assertEqual(events, [born, married, living_birth])                # by year; signed in: living birthdays too
    self.assertEqual(len(week), 1)                                         # the week too, today or not
    from django.contrib.auth.models import AnonymousUser
    from events.anniversaries import anniversaries
    signed_out = anniversaries(self.request(AnonymousUser()), days=[today])
    self.assertNotIn(living_birth, signed_out)                              # signed out: only of the dead

  def test_milestones_and_history_only(self):
    today = date(2026, 3, 9)
    invasion = Event.objects.create(kind='historical', title='Inval Japan', year=1942, month=3, day=9, user=self.editor)
    move = self.event('migration', [self.person('Albert')], today, 1946)
    events, _week = blocks.on_this_day(self.request(self.reader), today)
    self.assertEqual(events, [invasion])                                   # a teaser: not a migration
    from events.anniversaries import anniversaries
    self.assertEqual(anniversaries(self.request(self.reader), days=[today]), [invasion, move])   # the calendar: every kind

  def test_the_coming_week_on_an_empty_day(self):
    today = date(2026, 10, 3)
    person = self.person('Corry')
    soon = self.event('death', [person], today + timedelta(days=3), 1994)
    events, week = blocks.on_this_day(self.request(self.reader), today)
    self.assertEqual((events, week), ([], [soon]))


class DashboardPageTests(DashboardTestCase):
  def test_editor_sees_the_work_blocks(self):
    client = Client()
    client.force_login(self.editor)
    html = client.get('/').content.decode().replace('"', '')
    self.assertIn('data-cmnsd-upload=/content/new/upload/', html)          # the inbox's dropzone
    self.assertIn('data-upload-count=#dashboard-inbox-count', html)
    self.assertIn('data-upload-thumbs=#dashboard-drafts', html)                # new uploads join the strip
    self.assertIn('id=dashboard-drafts', html)                                   # there even while empty

  def test_reader_and_visitor_do_not(self):
    client = Client()
    client.force_login(self.reader)
    self.assertNotIn('data-cmnsd-upload', client.get('/').content.decode())
    visitor = Client().get('/')
    self.assertEqual(visitor.status_code, 200)
    html = visitor.content.decode()
    self.assertIn('/accounts/login/', html)                                 # a way in
    self.assertIn('/accounts/register/', html)
    self.assertNotIn('dashboard__block', html)                              # nothing advertised
    self.assertNotIn('nav-menu', html)                                      # no "more" menu
    self.assertNotIn('/events/', html)

  def test_visitor_sees_what_is_public(self):
    from content.models import Content
    self.person('Cornelis', visibility='p', family_connection='possibly_family')   # possibly family counts too
    self.person('Verborgen')                                                    # family, members only
    for name in ('Akte', 'Brief', 'Kaart', 'Foto', 'Krant'):
      Content.objects.create(name=name, kind='document', user=self.editor, status='p', visibility='p')
    Content.objects.create(name='Geheim', kind='document', user=self.editor, status='p', visibility='c')
    html = Client().get('/').content.decode().replace('"', '')
    self.assertIn('Part of the archive is open to everyone', html)
    self.assertIn('1 person →', html)
    self.assertIn('5 photos and documents →', html)
    self.assertEqual(html.count('<a class=content-card'), 4)                  # the newest four
    self.assertNotIn('Geheim', html)
    self.assertNotIn('content-grid-pills', html)                              # just the cards

  def test_visitor_sees_only_the_part_that_is_public(self):
    self.person('Cornelis', visibility='p')
    html = Client().get('/').content.decode().replace('"', '')
    self.assertIn('1 person →', html)
    self.assertNotIn('photos and documents →', html)
    self.assertNotIn('content-card', html)

  def test_nothing_public_nothing_shown(self):
    self.person('Verborgen')
    self.assertNotIn('dashboard__open', Client().get('/').content.decode())

  def test_signed_in_no_hint(self):
    self.person('Cornelis', visibility='p')
    client = Client()
    client.force_login(self.reader)
    self.assertNotIn('dashboard__open', client.get('/').content.decode())

  def test_loose_ends_are_for_editors(self):
    self.person('Zonder geboorte')
    client = Client()
    client.force_login(self.editor)
    response = client.get('/dashboard/loose-ends/no-birth/')
    self.assertContains(response, 'Zonder geboorte')
    reader = Client()
    reader.force_login(self.reader)
    self.assertEqual(reader.get('/dashboard/loose-ends/no-birth/').status_code, 404)
    self.assertEqual(client.get('/dashboard/loose-ends/nonsense/').status_code, 404)

  def test_loose_ends_in_two_groups(self):
    from dashboard import blocks
    self.assertTrue(set(blocks.LOW_IMPACT) <= set(blocks.LOOSE_ENDS))
    rows = [('no-birth', 'a', 1, None), ('low-resolution', 'b', 2, None), ('no-parents', 'c', 3, None)]
    groups = blocks.loose_end_groups(rows)
    self.assertEqual([(key, [row[0] for row in group]) for key, _label, group in groups], [('high', ['no-birth']), ('low', ['low-resolution', 'no-parents'])])
    self.assertEqual(len(blocks.loose_end_groups(rows[1:])), 1)            # an empty group isn't shown
    self.person('Zonder geboorte')
    client = Client()
    client.force_login(self.editor)
    html = client.get('/').content.decode().replace('"', '')
    self.assertIn('dashboard__loose-ends-group', html)
    self.assertIn('data-cmnsd-section=dashboard.low-impact open', html)   # no parents either: folds, open until folded

  def test_people_without_parents_family_names_first(self):
    from django.test import override_settings
    from dashboard import blocks
    married_in = self.person('Aagje', last_name='Aalders', family_connection='family')
    born = self.person('Zeger', last_name='coomans', family_connection='family')       # any case
    married = self.person('Bets', last_name='Brink', married_name='Coomans', family_connection='family')   # married to the name: not born with it
    with override_settings(FAMILIES=['Coomans', 'Bake']):
      order = list(blocks.loose_end_items('no-parents', self.request(self.editor)))
    self.assertEqual(order, [born, married_in, married])
    with override_settings(FAMILIES=[]):
      self.assertEqual(list(blocks.loose_end_items('no-parents', self.request(self.editor))), [married_in, married, born])

  def test_logo_and_menu_lead_home(self):
    client = Client()
    client.force_login(self.reader)
    html = client.get('/people/').content.decode().replace('"', '')
    self.assertIn('class=app-topbar__logo href=/>', html)


class AnotherFromTheArchiveTests(DashboardTestCase):
  def test_another_answers_only_the_block(self):
    """"Another" (list.js) swaps the block in place: JSON with its html, not the page."""
    client = Client()
    client.force_login(self.reader)
    response = client.get('/', headers={'x-requested-with': 'XMLHttpRequest', 'accept': 'application/json'})
    html = response.json()['html']
    self.assertNotIn('<html', html)
    # Only the item: the heading with "Another" stays on the page.
    self.assertNotIn('data-cmnsd-target', html)

  def test_another_swaps_only_the_item(self):
    from content.models import Content
    Content.objects.create(name='Strand', user=self.reader, status='p', visibility='c', kind='photo', file='x.jpg')
    client = Client()
    client.force_login(self.reader)
    page = client.get('/').content.decode().replace('"', '')
    self.assertNotIn('data-cmnsd-section=dashboard.random', page)   # the closer doesn't fold
    self.assertIn('data-cmnsd-target=#from-the-archive', page)
    self.assertIn('id=from-the-archive', page)

  def test_signed_out_gets_the_welcome(self):
    response = Client().get('/', headers={'x-requested-with': 'XMLHttpRequest'})
    self.assertNotIn('from-the-archive', response.content.decode())


class LooseEndRulesTests(DashboardTestCase):
  def items(self, name):
    return list(blocks.loose_end_items(name, self.request(self.editor)).distinct())

  def test_no_birth_leaves_outsiders_out(self):
    family, possibly = self.person('Willem'), self.person('Jan', family_connection='possibly_family')
    self.person('Jeroen', family_connection='outsider')                         # an author: in the archive for his books
    born = self.person('Bob')
    self.event('birth', [born], date(1910, 9, 23), 1910)
    self.assertEqual(set(self.items('no-birth')), {family, possibly})

  def test_no_death_born_over_a_century_ago(self):
    old, recent, buried, unknown = self.person('Oud'), self.person('Jong'), self.person('Begraven'), self.person('Onbekend')
    outsider = self.person('Schrijver', family_connection='outsider')
    for person, year in ((old, 1880), (recent, 1980), (buried, 1870), (outsider, 1850)):
      self.event('birth', [person], date(year, 1, 1), year)
    Event.objects.create(kind='death', user=self.editor).people.set([buried])        # a death without a date counts
    self.assertEqual(self.items('no-death'), [old])                                   # unknown: no birth year to go by

  def test_lone_places(self):
    from places.models import Place
    nederland = Place.objects.create(name='Nederland', user=self.editor)
    Place.objects.create(name='Hazerswoude', parent=nederland, user=self.editor)        # in the tree
    oirschot, oceaan = Place.objects.create(name='Oirschot', user=self.editor), Place.objects.create(name='Indische Oceaan', user=self.editor)
    self.assertEqual(self.items('lone-places'), [oceaan, oirschot])
    client = Client()
    client.force_login(self.editor)
    html = client.get('/dashboard/loose-ends/lone-places/').content.decode()
    self.assertIn(oirschot.get_absolute_url(), html)
    self.assertNotIn('Hazerswoude', html)
    client.post('/dashboard/loose-ends/lone-places/', {'object_id': oceaan.pk, 'note': 'een oceaan ligt nergens in'})
    self.assertEqual(self.items('lone-places'), [oirschot])                               # fine as it is

  def test_other_events_ask_whether_a_kind_fits(self):
    """Every 'other' event, until it gets its kind or is fine as it is."""
    move = Event.objects.create(kind='other', title='Verhuizing naar Medan', user=self.editor)   # a migration, really
    appointment = Event.objects.create(kind='other', title='Benoeming tot ambtenaar', user=self.editor)
    Event.objects.create(kind='migration', title='Vertrek', user=self.editor)                 # has its kind
    self.assertEqual(set(self.items('other-events')), {move, appointment})

  def test_undocumented_events(self):
    """Events with people, not history, without an item documenting them
    that this viewer may see."""
    from content.models import Content
    proven, unproven, hidden_proof = (self.event('birth', [self.person(n)], date(1900, 1, 1), 1900) for n in ('Bewezen', 'Onbewezen', 'Verborgen'))
    Content.objects.create(name='Akte', user=self.editor, status='p', visibility='c').events.add(proven)
    secret = get_user_model().objects.create(username='geheim')
    Content.objects.create(name='Privé', user=secret, status='p', visibility='q').events.add(hidden_proof)   # not for the editor
    self.event('historical', [], date(1942, 3, 9), 1942)                                  # history: its source is its description
    Event.objects.create(kind='other', title='Zonder mensen', user=self.editor)              # no people: nothing to prove for
    self.assertEqual(set(self.items('undocumented-events')), {unproven, hidden_proof})
    from .progress import bar
    summary = bar('undocumented-events', self.request(self.editor))['summary']
    self.assertTrue(summary.startswith('1 of 3'), summary)                                 # proven: done

  def test_a_source_cited_in_the_description(self):
    """A link, "Bron:" or "Uit:" in the description: documented, outside
    the archive - not to do, shown below it."""
    def described(text):
      event = self.event('residence', [self.person('Piet')], date(1913, 1, 1), 1913)
      event.description = text
      event.save()
      return event
    linked = described('[bron 2](https://www.delpher.nl/nl/kranten/view?x=1)')
    named = described("> Coomans, P. W. A. -- Landbouwer Bron: IGV: Kleian's Nieuw adresboek - 1913")
    from_ = described("Uit: IGV: Kleian's Nieuw adresboek - 1903")
    detail = described('Nabij vliegveld Semarang')                                         # what happened, not a source
    spring = described('Bij de bronzen beelden')                                           # not the word "bron"
    self.assertEqual(set(self.items('undocumented-events')), {detail, spring})
    self.assertEqual(set(blocks.cited_events(self.request(self.editor))), {linked, named, from_})
    from .progress import bar
    progress = bar('undocumented-events', self.request(self.editor))
    self.assertTrue(progress['summary'].startswith('3 of 5'), progress['summary'])          # cited: done
    self.client.force_login(self.editor)
    page = self.client.get('/dashboard/loose-ends/undocumented-events/').content.decode()
    self.assertIn('Kleian', page)                                                           # its description

  def test_events_by_kind(self):
    """A pill per kind (?kind=): one kind at a time - also after "fine as it is"."""
    birth = self.event('birth', [self.person('Kind')], date(1900, 1, 1), 1900)
    marriage = self.event('marriage', [self.person('Bruid')], date(1925, 6, 1), 1925)
    self.client.force_login(self.editor)
    url = '/dashboard/loose-ends/undocumented-events/'
    page = self.client.get(url + '?kind=marriage')
    self.assertEqual(page.context['items'], [marriage])
    self.assertEqual([value for value, _label, _count in page.context['kinds']], ['', 'birth', 'marriage'])
    self.assertEqual(len(self.client.get(url + '?kind=bogus').context['items']), 2)       # unknown: all
    response = self.client.post(url + '?kind=birth', {'object_id': birth.pk})
    self.assertEqual(response['Location'], url + '?kind=birth')

  def test_open_transcripts(self):
    from content.models import Content, Transcript
    item = Content.objects.create(name='Krant', kind='document', user=self.editor, status='p', visibility='c')
    Transcript.objects.create(content=item, kind='original', language='nl', method='automatic', text='OCR')
    checked = Content.objects.create(name='Brief', kind='document', user=self.editor, status='p', visibility='c')
    Transcript.objects.create(content=checked, kind='original', language='nl', method='automatic_checked', text='OK')
    unfinished = Content.objects.create(name='Dagboek', kind='document', user=self.editor, status='p', visibility='c')
    Transcript.objects.create(content=unfinished, kind='original', language='nl', method='manual', text='Half', incomplete=True)
    self.assertEqual(self.items('open-transcripts'), [item, unfinished])            # unchecked, and incomplete


class ContentDraftsTests(DashboardTestCase):
  def test_draft_cards_are_marked_and_authors_are_outsiders(self):
    from content.models import Content
    Content.objects.create(name='Klad', kind='photo', user=self.editor, status='c', visibility='c')
    book = Content.objects.create(name='Boek', kind='book', user=self.editor, status='p', visibility='c')
    client = Client()
    client.force_login(self.editor)
    html = client.get('/content/').content.decode().replace('"', '')
    self.assertIn('content-card--draft', html)
    client.post('/ui/edit/', {'on': '1', 'next': '/'})
    page = client.get(book.get_absolute_url()).content.decode().replace('"', '')
    self.assertIn('/api/person/new/?family_connection=outsider', page)   # a new author: an outsider


class MarkedLooseEndTests(DashboardTestCase):
  """The "Loose end" tag: whatever carries it is listed under loose ends."""

  def setUp(self):
    super().setUp()
    from core.models import Tag
    from core.tags import LOOSE_END_SLUG
    self.tag = Tag.objects.get_or_create(slug=LOOSE_END_SLUG, parent=None, defaults={'name': 'Loose end', 'user': self.editor, 'status': 'p', 'visibility': 'c'})[0]

  def test_marked_people_and_content(self):
    from content.models import Content
    person = self.person('Uitzoeken')
    person.tags.add(self.tag)
    item = Content.objects.create(name='Onduidelijke foto', kind='photo', user=self.editor, status='p', visibility='c')
    item.tags.add(self.tag)
    event = Event.objects.create(kind='historical', title='Welk schip?', year=1950, user=self.editor, status='p')
    event.tags.add(self.tag)                                       # an event too (issue #505)
    rows = {name: count for name, _label, count, _bar in blocks.loose_ends(self.request(self.editor))}
    self.assertEqual(rows['marked'], 3)
    client = Client()
    client.force_login(self.editor)
    html = client.get('/dashboard/loose-ends/marked/').content.decode()
    self.assertIn('Uitzoeken', html)
    self.assertIn('Onduidelijke foto', html)
    self.assertIn('Welk schip?', html)


class InboxDraftsTests(DashboardTestCase):
  """The inbox: draft content, people and events of the user."""

  def test_draft_people_and_events_counted_and_listed(self):
    Person.objects.create(given_name='Klad', user=self.editor, status='c', visibility='c')
    Event.objects.create(kind='historical', title='Klad-gebeurtenis', status='c', user=self.editor)
    Person.objects.create(given_name='Gepubliceerd', user=self.editor, status='p', visibility='c')
    from content.views.upload import inbox_total
    self.assertEqual(inbox_total(self.editor), 2)
    client = Client()
    client.force_login(self.editor)
    html = client.get('/content/inbox/').content.decode()
    self.assertIn('Klad', html)
    self.assertIn('Klad-gebeurtenis', html)
    self.assertNotIn('Gepubliceerd', html)
    self.assertIn('2 drafts', html)


class AddPersonTests(DashboardTestCase):
  """"Add person" - in the More menu and on the people list, for those
  who may add people; their drafts in the inbox."""

  def test_menu_and_list(self):
    client = Client()
    client.force_login(self.editor)
    html = client.get('/people/').content.decode().replace('"', '')
    self.assertEqual(html.count('href=/people/new/'), 2)                    # the menu and the list
    reader = Client()
    reader.force_login(self.reader)
    self.assertNotIn('/people/new/', reader.get('/people/').content.decode())

  def test_inbox_without_add_content(self):
    genealogist = self.user('genealogist', 'add_person')
    client = Client()
    client.force_login(genealogist)
    html = client.get('/content/inbox/').content.decode().replace('"', '')
    self.assertIn('href=/content/inbox/', html)
    self.assertNotIn('href=/content/new/', html)
    reader = Client()
    reader.force_login(self.reader)
    self.assertEqual(reader.get('/content/inbox/').status_code, 403)


class YearsAgoTests(TestCase):
  """How long ago, as sure as the date: about / at least / at most."""

  def test_qualifiers(self):
    from dashboard.templatetags.dashboard import years_ago
    years = date.today().year - 1900
    self.assertEqual(years_ago(Event(kind='birth', year=1900)), f'{years} years ago')
    self.assertEqual(years_ago(Event(kind='birth', year=1900, date_qualifier='circa')), f'about {years} years ago')
    self.assertEqual(years_ago(Event(kind='birth', year=1900, date_qualifier='before')), f'at least {years} years ago')
    self.assertEqual(years_ago(Event(kind='birth', year=1900, date_qualifier='after')), f'at most {years} years ago')


class UndatedPerPersonTests(DashboardTestCase):
  """Undated events: one list, each person's together (birth first), each
  event once, events without (visible) people last."""

  def test_order(self):
    anna, bert = self.person('Anna', last_name='Aal'), self.person('Bert', last_name='Bos')
    hidden = Person.objects.create(given_name='Verborgen', last_name='Aaa', user=get_user_model().objects.create(username='x'), status='p', visibility='q')
    loose = Event.objects.create(kind='historical', title='Ergens', user=self.editor)
    death = Event.objects.create(kind='death', user=self.editor)
    death.people.set([bert])
    marriage = Event.objects.create(kind='marriage', user=self.editor)
    marriage.people.set([bert, anna, hidden])
    birth = Event.objects.create(kind='birth', user=self.editor)
    birth.people.set([bert])
    Event.objects.create(kind='birth', year=1900, user=self.editor).people.set([anna])   # dated: not here
    events = blocks.events_by_person(Event.objects.filter(year__isnull=True), self.request(self.editor))
    self.assertEqual([e.pk for e in events], [marriage.pk, birth.pk, death.pk, loose.pk])   # Aal (not hidden Aaa), Bos, nobody
    client = Client()
    client.force_login(self.editor)
    html = client.get('/dashboard/loose-ends/undated-events/').content.decode()
    self.assertNotIn('Verborgen', html)


class LowResolutionTests(DashboardTestCase):
  """Images under LOW_RESOLUTION_PIXELS, smallest first - by total pixels,
  so a narrow clipping counts as what it is."""

  def test_smallest_first(self):
    from content.models import Content
    make = lambda name, w, h: Content.objects.create(name=name, kind='photo', user=self.editor, status='p', visibility='c', width=w, height=h)
    tiny, small = make('Klein', 200, 150), make('Smal', 1013, 198)
    make('Groot', 1200, 900)
    Content.objects.create(name='Onbekend', kind='photo', user=self.editor, status='p', visibility='c')   # not measured: not here
    self.assertEqual([c.pk for c in blocks.loose_end_items('low-resolution', self.request(self.editor))], [tiny.pk, small.pk])
    client = Client()
    client.force_login(self.editor)
    self.assertContains(client.get('/dashboard/loose-ends/low-resolution/'), '200 × 150')


class DismissalTests(DashboardTestCase):
  """"Fine as it is" (LooseEndDismissal): off one loose end - and its count
  - not the others; restorable; only an item that loose end holds."""

  def setUp(self):
    super().setUp()
    from content.models import Content
    self.clipping = Content.objects.create(name='Knipsel', kind='photo', user=self.editor, status='p', visibility='c', width=300, height=100)
    self.client = Client()
    self.client.force_login(self.editor)

  def rows(self, name):
    return {n: count for n, _label, count, _bar in blocks.loose_ends(self.request(self.editor))}.get(name, 0)

  def test_dismiss_and_restore(self):
    self.assertEqual(self.rows('low-resolution'), 1)
    self.assertEqual(self.rows('photos-without-people'), 1)
    self.client.post('/dashboard/loose-ends/low-resolution/', {'object_id': self.clipping.pk, 'note': 'Delpher, beter wordt het niet'})
    self.assertEqual(self.rows('low-resolution'), 0)
    self.assertEqual(self.rows('photos-without-people'), 1)                     # other checks: still there
    dismissed = self.client.get('/dashboard/loose-ends/low-resolution/?dismissed=1').content.decode()
    self.assertIn('Knipsel', dismissed)
    self.assertIn('Delpher, beter wordt het niet', dismissed)
    self.client.post('/dashboard/loose-ends/low-resolution/', {'object_id': self.clipping.pk, 'action': 'restore'})
    self.assertEqual(self.rows('low-resolution'), 1)

  def test_only_what_the_loose_end_holds(self):
    from content.models import Content
    sharp = Content.objects.create(name='Scherp', kind='photo', user=self.editor, status='p', visibility='c', width=4000, height=3000)
    self.assertEqual(self.client.post('/dashboard/loose-ends/low-resolution/', {'object_id': sharp.pk}).status_code, 404)
    self.assertEqual(self.client.post('/dashboard/loose-ends/marked/', {'object_id': self.clipping.pk}).status_code, 404)
    reader = Client()
    reader.force_login(self.reader)
    self.assertEqual(reader.post('/dashboard/loose-ends/low-resolution/', {'object_id': self.clipping.pk}).status_code, 404)

  def test_goes_with_its_item(self):
    from dashboard.models import LooseEndDismissal
    self.client.post('/dashboard/loose-ends/low-resolution/', {'object_id': self.clipping.pk})
    self.assertEqual(LooseEndDismissal.objects.count(), 1)
    self.clipping.delete()
    self.assertEqual(LooseEndDismissal.objects.count(), 0)



class NoSourceTests(DashboardTestCase):
  """Published documents - newspaper, advertisement, publication excerpt -
  without a source: almost always forgotten."""

  def make(self, name, kind, source='', **fields):
    from content.models import Content
    item = Content.objects.create(name=name, kind='document', user=self.editor, status='p', visibility='c', source=source, **fields)
    detail = item.get_detail()
    detail.document_kind = kind
    detail.save()
    return item

  def test_which(self):
    clipping = self.make('Krantenbericht', 'newspaper')
    advert = self.make('Advertentie', 'advertisement', source='   ')              # spaces don't count
    excerpt = self.make('Hoofdstuk', 'publication_excerpt')
    self.make('Met bron', 'newspaper', source='Delpher, Het Vaderland 3-4-1921')
    self.make('Akte', 'civil_record')                                            # an archive's record: not here
    self.make('Brief', 'correspondence')
    self.make('Pagina 2', 'newspaper', parent=clipping)                          # a part: its whole's source
    items = list(blocks.loose_end_items('no-source', self.request(self.editor)))
    self.assertEqual(set(items), {clipping, advert, excerpt})
    self.assertEqual(items[0], excerpt)                                          # newest first

  def test_on_the_dashboard_with_a_bar(self):
    from dashboard.progress import bar
    self.make('Krantenbericht', 'newspaper')
    self.make('Met bron', 'advertisement', source='Delpher')
    rows = {name: count for name, _label, count, _bar in blocks.loose_ends(self.request(self.editor))}
    self.assertEqual(rows.get('no-source'), 1)
    self.assertEqual(bar('no-source', self.request(self.editor))['summary'], '1 of 2 done (50%)')

  def test_the_page(self):
    self.make('Krantenbericht', 'newspaper')
    self.client.force_login(self.editor)
    page = self.client.get('/dashboard/loose-ends/no-source/').content.decode()
    self.assertIn('Krantenbericht', page)
    self.assertRegex(page, r'dashboard__thumb-meta[^>]*>newspaper<')             # its type beside it


class ColonialPlaceNameTests(DashboardTestCase):
  """Events from 17 August 1945 with a place under Nederlands Indië (issue
  #516): the colonial name used for a time it no longer applied. A date
  that could be either side counts."""

  def setUp(self):
    super().setUp()
    from places.models import Place
    self.colony = Place.objects.create(name='Nederlands Indië', user=self.editor)
    self.town = Place.objects.create(name='Soerabaja', parent=self.colony, user=self.editor)
    self.later = Place.objects.create(name='Surabaya', user=self.editor)
    self.anna = self.person('Anna')

  def at(self, place, year, month=None, day=None, qualifier='exact', kind='birth'):
    event = Event.objects.create(kind=kind, year=year, month=month, day=day, date_qualifier=qualifier, user=self.editor)
    event.people.set([self.anna])
    event.places.set([place])
    return event

  def found(self):
    return list(blocks.loose_end_items('colonial-place-names', self.request(self.editor)))

  def test_which(self):
    after = self.at(self.town, 1945, 8, 17)                       # the day itself
    bare = self.at(self.town, 1945)                               # either side: asked
    august = self.at(self.town, 1945, 8)                          # August without a day: either side
    later = self.at(self.town, 1953, 8, 4, kind='death')
    maybe = self.at(self.town, 1946, qualifier='before')          # before 1946: could be late 1945
    self.at(self.town, 1945, 8, 16)                               # the day before
    self.at(self.town, 1930)
    self.at(self.town, 1945, qualifier='before')                  # before 1945: earlier
    self.at(self.town, 1944, qualifier='after')                   # after 1944: not asked
    self.at(self.later, 1950)                                     # the later name: right
    self.at(self.colony, None)                                    # no date
    self.assertEqual(self.found(), [bare, august, after, maybe, later])   # oldest first

  def test_the_country_itself_and_deeper(self):
    from places.models import Place
    street = Place.objects.create(name='Kaliasin', parent=self.town, user=self.editor)
    deep, country = self.at(street, 1950), self.at(self.colony, 1951)
    self.assertEqual(self.found(), [deep, country])

  def test_fine_as_it_is_and_the_page(self):
    event = self.at(self.town, 1948, 3, 1, kind='marriage')
    rows = {name: count for name, _label, count, _bar in blocks.loose_ends(self.request(self.editor))}
    self.assertEqual(rows.get('colonial-place-names'), 1)
    self.client.force_login(self.editor)
    page = self.client.get('/dashboard/loose-ends/colonial-place-names/').content.decode()
    self.assertIn('Soerabaja', page)
    from django.contrib.contenttypes.models import ContentType
    from dashboard.models import LooseEndDismissal
    LooseEndDismissal.objects.create(name='colonial-place-names', content_type=ContentType.objects.get_for_model(Event), object_id=event.pk, user=self.editor)
    self.assertEqual(self.found(), [])

  @override_settings(COLONIAL_PLACE_NAMES={})
  def test_without_a_rule(self):
    self.at(self.town, 1950)
    self.assertEqual(self.found(), [])


class NoTranscriptTests(DashboardTestCase):
  """Scanned documents without a transcript - images, not PDFs (yet)."""

  def test_which(self):
    from content.models import Content, Transcript
    make = lambda name, file: Content.objects.create(name=name, kind='document', user=self.editor, status='p', visibility='c', file=file)
    scan, pdf, done = make('Brief', 'content/2026/brief.jpg'), make('Akte', 'content/2026/akte.pdf'), make('Kaart', 'content/2026/kaart.png')
    Transcript.objects.create(content=done, kind='original', language='nl', method='manual', text='Klaar')
    self.assertEqual(list(blocks.loose_end_items('no-transcript', self.request(self.editor))), [scan])

  def test_identity_documents_need_none(self):
    from content.models import Content
    from dashboard.progress import bar
    make = lambda name: Content.objects.create(name=name, kind='document', user=self.editor, status='p', visibility='c', file=f'content/2026/{name}.jpg')
    letter, passport = make('Brief'), make('Paspoortaanvraag')
    detail = passport.get_detail()
    detail.document_kind = 'identity'                                            # a form: its people tagged, not transcribed
    detail.save()
    self.assertEqual(list(blocks.loose_end_items('no-transcript', self.request(self.editor))), [letter])
    self.assertEqual(bar('no-transcript', self.request(self.editor))['total'], 1)   # nor counted in the documents bar

  def test_delpher_first(self):
    from content.models import Content
    make = lambda name, source='': Content.objects.create(name=name, kind='document', user=self.editor, status='p', visibility='c', file=f'content/2026/{name}.jpg', source=source)
    clipping = make('Knipsel', 'https://www.delpher.nl/nl/kranten/view?identifier=ddd:1')
    letter = make('Brief')                                                       # newer, but not from Delpher
    self.assertEqual(list(blocks.loose_end_items('no-transcript', self.request(self.editor))), [clipping, letter])


class AccountsTests(DashboardTestCase):
  """dashboard/accounts/: waiting accounts approved or declined, activity -
  for staff who may change users."""

  def setUp(self):
    super().setUp()
    User = get_user_model()
    self.staff = self.user('beheer', 'change_user')
    self.staff.is_staff = True
    self.staff.save()
    self.client = Client()
    self.client.force_login(self.staff)
    self.new = User.objects.create(username='nieuw', is_active=False)

  def test_the_reason_they_gave(self):
    """Why they'd like an account (cmnsd RegistrationRequest), under their
    name - "no reason given" for one from before; declined, it goes too."""
    from cmnsd.models import RegistrationRequest
    User = get_user_model()
    asked = User.objects.create(username='nicht', is_active=False)
    RegistrationRequest.objects.create(user=asked, reason='Nicht van Eric, via de verjaardag')
    page = self.client.get('/dashboard/accounts/').content.decode()
    self.assertIn('Nicht van Eric, via de verjaardag', page)
    self.assertIn('no reason given', page)                                  # nieuw, from before
    self.client.post('/dashboard/accounts/', {'account': asked.pk, 'action': 'decline'})
    self.assertFalse(RegistrationRequest.objects.exists())

  def test_the_registration_form_asks(self):
    """With approval, registering asks why - in this site's words."""
    from django.test import override_settings
    with override_settings(CMNSD_REGISTRATION_REQUIRES_APPROVAL=True):
      page = Client().get('/accounts/register/').content.decode()
    self.assertIn('how are you related to the family', page)

  def test_only_staff_who_may_change_users(self):
    other = Client()
    other.force_login(self.editor)
    self.assertEqual(other.get('/dashboard/accounts/').status_code, 404)
    page = self.client.get('/dashboard/accounts/').content.decode()
    self.assertIn('nieuw', page)
    home = self.client.get('/').content.decode()
    self.assertIn('/dashboard/accounts/', home)                                       # the dashboard block
    self.assertNotIn('/admin/auth/user/', home)                                       # informative only: no buttons there

  def test_approve_and_decline(self):
    from django.contrib.auth.models import Group
    Group.objects.create(name='Visitors')
    with self.settings(REGISTER_DEFAULT_GROUPS=['Visitors']):
      self.client.post('/dashboard/accounts/', {'account': self.new.pk, 'action': 'approve'})
    self.new.refresh_from_db()
    self.assertTrue(self.new.is_active)
    self.assertTrue(self.new.groups.filter(name='Visitors').exists())
    other = get_user_model().objects.create(username='nee', is_active=False)
    self.client.post('/dashboard/accounts/', {'account': other.pk, 'action': 'decline'})
    self.assertFalse(get_user_model().objects.filter(pk=other.pk).exists())
    # Someone who signed in before is never deleted from here.
    self.reader.is_active = False
    self.reader.save()
    get_user_model().objects.filter(pk=self.reader.pk).update(last_login='2026-01-01T00:00:00Z')
    self.client.post('/dashboard/accounts/', {'account': self.reader.pk, 'action': 'decline'})
    self.assertTrue(get_user_model().objects.filter(pk=self.reader.pk).exists())

  def test_approved_they_get_an_email(self):
    """Approve mails them that they can sign in - in their language, with
    the sign-in page and their username; "approve and send" doesn't (a
    login link comes instead); no address: staff are told."""
    from django.core import mail
    from django.test import override_settings
    self.new.email = 'nieuw@example.org'
    self.new.save()
    with override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend'):
      response = self.client.post('/dashboard/accounts/', {'account': self.new.pk, 'action': 'approve'}, follow=True, HTTP_ACCEPT_LANGUAGE='nl')
    self.assertEqual(len(mail.outbox), 1)
    self.assertEqual(mail.outbox[0].to, ['nieuw@example.org'])
    self.assertIn('/accounts/login/', mail.outbox[0].body)
    self.assertIn('nieuw', mail.outbox[0].body)
    self.assertIn('is approved', mail.outbox[0].subject)                    # the site's language - not staff's (nl)
    self.assertIn('heeft een e-mail gekregen', response.content.decode())    # staff are told in theirs
    quiet = get_user_model().objects.create(username='zonder', is_active=False)
    with override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend'):
      response = self.client.post('/dashboard/accounts/', {'account': quiet.pk, 'action': 'approve'}, follow=True)
    self.assertEqual(len(mail.outbox), 1)
    self.assertIn('has no email address', response.content.decode())

  def test_email_and_login_links(self):
    """The email address on each account; with login links on, "send login
    link" (or why not), the open invite, and "approve and send"."""
    from django.test import override_settings
    from cmnsd.models import LoginLink
    self.reader.email = 'lezer@example.org'
    self.reader.save()
    self.new.email = 'nieuw@example.org'
    self.new.save()
    with override_settings(CMNSD_LOGIN_LINKS=False):
      page = self.client.get('/dashboard/accounts/').content.decode()
    self.assertIn('lezer@example.org', page)
    self.assertNotIn('/accounts/login/link/send/', page)                         # off
    with override_settings(CMNSD_LOGIN_LINKS=True, EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend'):
      page = self.client.get('/dashboard/accounts/').content.decode().replace('&amp;', '&')
      self.assertIn(f'/accounts/login/link/send/?user={self.reader.pk}&back=/dashboard/accounts/', page)
      self.assertIn('value=approve_send', page.replace('"', ''))
      self.assertIn(f'/admin/auth/user/{self.reader.pk}/change/', page)          # edit: e.g. to add an address
      response = self.client.post('/dashboard/accounts/', {'account': self.new.pk, 'action': 'approve_send'})
      self.assertRedirects(response, f'/accounts/login/link/send/?user={self.new.pk}&back=%2Fdashboard%2Faccounts%2F', fetch_redirect_response=False)
      self.new.refresh_from_db()
      self.assertTrue(self.new.is_active)
      self.assertNotIn('/accounts/login/link/copy/', page)                     # copying: superusers only
      self.client.post('/accounts/login/link/send/', {'user': self.reader.pk})
      page = self.client.get('/dashboard/accounts/').content.decode()
      self.assertIn('login link from beheer', page)
      link = LoginLink.objects.get(user=self.reader)
      self.assertIn(f'/accounts/login/link/{link.pk}/revoke/', page)             # the open link, to revoke
      self.staff.is_superuser = True
      self.staff.save()
      self.assertIn('/accounts/login/link/copy/', self.client.get('/dashboard/accounts/').content.decode())

  def test_activity(self):
    from dashboard import accounts
    from notes.models import Note
    Note.objects.create(user=self.editor, title='Vraag')
    rows = {a.username: a for a in accounts.activity()}
    self.assertEqual(rows['editor'].last_activity_kind, 'note')
    self.assertIsNone(rows['reader'].last_activity)


class NumbersTests(DashboardTestCase):
  """The archive in numbers: comments, notes and tags too - each as far as
  this viewer may see it."""

  def test_counts(self):
    from notes.models import Note
    Note.objects.create(user=self.editor, title='Gedeeld', status='p', visibility='c')
    Note.objects.create(user=self.editor, title='Alleen van mij', status='p', visibility='q')
    self.assertEqual(blocks.numbers(self.request(self.editor))['notes'], 2)
    self.assertEqual(blocks.numbers(self.request(self.reader))['notes'], 1)   # someone else's private note: not counted
    client = Client()
    client.force_login(self.reader)
    html = client.get('/').content.decode().replace('"', '')
    self.assertIn('href=/notes/', html)
    self.assertIn('href=/comments/', html)

  def test_people_counts_family_only(self):
    """As the People list it links to shows by default."""
    before = blocks.numbers(self.request(self.editor))['people']
    self.person('Familie')
    self.person('Schrijver', family_connection='outsider')
    self.person('Misschien', family_connection='possibly_family')
    self.assertEqual(blocks.numbers(self.request(self.editor))['people'], before + 1)


class ProgressTests(DashboardTestCase):
  """dashboard/progress.py: what's done behind the loose ends, as bars."""

  def test_people_in_four_parts(self):
    from dashboard.progress import bar
    both, birth, death, neither = (self.person(n) for n in ('Beide', 'Geboren', 'Gestorven', 'Niets'))
    self.person('Schrijver', family_connection='outsider')                          # not counted
    for person in (both, birth):
      self.event('birth', [person], date(1900, 1, 1), 1900)
    for person in (both, death):
      Event.objects.create(kind='death', user=self.editor).people.set([person])
    result = bar('no-birth', self.request(self.editor))
    self.assertEqual([(p['key'], p['count']) for p in result['segments']], [('both', 1), ('birth', 1), ('death', 1), ('none', 1)])
    self.assertEqual(result['segments'][0]['percent'], '25.00')                       # CSS-safe: a point, always

  def test_documents_in_three_parts(self):
    from content.models import Content, Transcript
    from dashboard.progress import bar
    make = lambda name: Content.objects.create(name=name, kind='document', user=self.editor, status='p', visibility='c', file=f'content/2026/{name}.jpg')
    done, open_, none = make('Klaar'), make('Half'), make('Leeg')
    Transcript.objects.create(content=done, kind='original', language='nl', method='manual', text='Klaar')
    Transcript.objects.create(content=open_, kind='original', language='nl', method='automatic', text='OCR')
    result = bar('open-transcripts', self.request(self.editor))                      # the group's bar, from either loose end
    self.assertEqual([(p['key'], p['count']) for p in result['segments']], [('done', 1), ('open', 1), ('none', 1)])

  def test_single_bar_counts_fine_as_it_is_done(self):
    from django.contrib.contenttypes.models import ContentType
    from dashboard.models import LooseEndDismissal
    from dashboard.progress import bar
    from people.models import Person, PersonRelation
    child, orphan, fine = self.person('Kind'), self.person('Wees'), self.person('Vondeling')
    PersonRelation.objects.create(person_from=self.person('Ouder'), person_to=child, relation_type='parent')
    LooseEndDismissal.objects.create(name='no-parents', content_type=ContentType.objects.get_for_model(Person), object_id=fine.pk, user=self.editor)
    summary = bar('no-parents', self.request(self.editor))['summary']
    self.assertIn('of 4 done', summary)                                                # Ouder has none either: 4 people
    self.assertTrue(summary.startswith('2 of 4'))                                      # Kind, and Vondeling: fine as it is
    for name in ('low-resolution', 'photos-without-people', 'undated-events', 'other-events', 'marked'):
      self.assertIsNone(bar(name, self.request(self.editor)))                          # no bar: little work, or no whole

  def test_on_the_dashboard_once_per_group_and_with_a_legend_on_the_page(self):
    for name in ('Een', 'Twee'):
      self.event('birth', [self.person(name)], date(1880, 1, 1), 1880)                # born long ago, no death: no-death
    self.person('Drie')                                                                # no birth: no-birth
    client = Client()
    client.force_login(self.editor)
    html = client.get('/').content.decode().replace('"', '')
    birth = html.split('loose-ends/no-birth/')[1].split('<li>')[0]                       # (the minifier drops </li>)
    death = html.split('loose-ends/no-death/')[1].split('<li>')[0]
    self.assertNotIn('class=loose-end-progress ', birth)                                   # one bar for both:
    self.assertEqual(death.count('class=loose-end-progress '), 1)                          # under the last of the two
    self.assertIn('loose-end-progress__part--birth', html)                                   # (an empty part is left out)
    page = client.get('/dashboard/loose-ends/no-death/').content.decode()
    self.assertIn('loose-end-progress__legend', page)



class PeopleWithoutRoleTests(DashboardTestCase):
  """People on items without a role (ContentPerson, issue #471): by item,
  only people this viewer may see; a bar of items done - every person on
  them with a role, or fine as it is."""

  def setUp(self):
    super().setUp()
    from content.models import Content
    self.photo = Content.objects.create(name='Kerstfeest', kind='photo', user=self.editor, status='p', visibility='c')
    self.letter = Content.objects.create(name='Brief', kind='document', user=self.editor, status='p', visibility='c')
    self.bare = Content.objects.create(name='Leeg', kind='photo', user=self.editor, status='p', visibility='c')
    self.ida, self.winke = self.person('Ida'), self.person('Winke')
    self.photo.people.add(self.ida, self.winke)
    self.letter.people.add(self.ida)

  def set_role(self, item, person, role):
    from content.models import ContentPerson
    ContentPerson.objects.filter(content=item, person=person).update(role=role)

  def test_items_and_counts(self):
    self.set_role(self.photo, self.ida, 'depicted')
    items = {item.name: item.without_role for item in blocks.loose_end_items('people-without-role', self.request(self.editor)).distinct()}
    self.assertEqual(items, {'Kerstfeest': 1, 'Brief': 1})                     # not an item without people

  def test_someone_hidden_doesnt_count(self):
    secret = Person.objects.create(given_name='Geheim', user=self.reader, status='p', visibility='q')
    self.bare.people.add(secret)
    names = {item.name for item in blocks.loose_end_items('people-without-role', self.request(self.editor))}
    self.assertNotIn('Leeg', names)

  def test_the_bar(self):
    from dashboard.progress import bar
    self.set_role(self.letter, self.ida, 'addressee')
    found = bar('people-without-role', self.request(self.editor))
    self.assertEqual({s['key']: s['count'] for s in found['segments']}, {'done': 1, 'none': 1})
    self.assertIn('1 of 2 done', found['summary'])

  def test_the_page_sets_roles_here(self):
    client = Client()
    client.force_login(self.editor)
    html = client.get('/dashboard/loose-ends/people-without-role/').content.decode().replace('"', '')
    self.assertIn(f'href={self.photo.get_absolute_url()}', html)                # to the item
    self.assertIn('data-cmnsd-action=set_person_role', html)                    # the menu, without edit mode
    self.assertIn('Winke', html)

  def test_no_remove_on_the_loose_end(self):
    client = Client()
    client.force_login(self.editor)
    html = client.get('/dashboard/loose-ends/people-without-role/').content.decode().replace('"', '')
    self.assertNotIn('data-cmnsd-action=unlink', html)                         # removing someone: on the item's page
    import json
    back = client.post(f'/api/content/{self.photo.token}/set_person_role/', json.dumps({'person': self.ida.token, 'role': 'depicted', 'roles_only': '1'}), content_type='application/json')
    self.assertNotIn('data-cmnsd-action=unlink', back.json()['html'].replace('"', ''))   # and not after a role is set

  def test_anniversaries_fold(self):
    client = Client()
    client.force_login(self.editor)
    html = client.get('/').content.decode().replace('"', '')
    self.assertIn('data-cmnsd-section=dashboard.week', html)                     # today's: only when there are any


class GrowthTests(DashboardTestCase):
  """The archive over the years (#484, dashboard/growth.py): totals and
  what was added per period, as the viewer may see them."""

  def added(self, obj, day):
    from datetime import datetime, time
    from django.utils import timezone
    type(obj).objects.filter(pk=obj.pk).update(date_created=timezone.make_aware(datetime.combine(day, time(12))))
    return obj

  def item(self, name, day, **fields):
    from content.models import Content
    fields = {'user': self.editor, 'status': 'p', 'visibility': 'c', **fields}
    return self.added(Content.objects.create(name=name, **fields), day)

  def test_the_step_follows_the_period(self):
    from .growth import step_for, MONTH, WEEK, DAY
    self.assertEqual(step_for(date(2022, 1, 1), date(2026, 12, 1)), MONTH)
    self.assertEqual(step_for(date(2026, 1, 1), date(2026, 12, 1)), WEEK)
    self.assertEqual(step_for(date(2026, 9, 1), date(2026, 10, 31)), DAY)

  def test_bounds_from_the_address(self):
    from .growth import parse_bound
    self.assertEqual(parse_bound('2023-12'), date(2023, 12, 1))
    self.assertEqual(parse_bound('2023-12', end=True), date(2023, 12, 31))
    self.assertEqual(parse_bound('2024-02', end=True), date(2024, 2, 29))
    self.assertEqual(parse_bound('2026-10-06'), date(2026, 10, 6))
    self.assertIsNone(parse_bound('morgen'))
    self.assertIsNone(parse_bound('2026-13'))

  def test_added_and_totals_per_month(self):
    from .growth import growth
    self.item('Oud', date(2022, 1, 5))
    self.item('Jan', date(2026, 1, 10))
    self.item('Jan 2', date(2026, 1, 10))          # the same moment: two, not one
    self.item('Mrt', date(2026, 3, 2))
    self.added(self.person('Anna'), date(2026, 3, 3))
    data = growth(self.request(self.editor), date(2025, 12, 1), date(2026, 4, 30), today=date(2026, 4, 30))
    self.assertEqual(data['step'], 'week')
    data = growth(self.request(self.editor), date(2024, 1, 1), date(2026, 4, 30), today=date(2026, 4, 30))
    self.assertEqual(data['step'], 'month')
    months = {p.start: p for p in data['periods']}
    self.assertEqual(months[date(2024, 1, 1)].totals['content'], 1)        # before the period: counted in
    self.assertEqual(months[date(2026, 1, 1)].added['content'], 2)
    self.assertEqual(months[date(2026, 2, 1)].added['content'], 0)         # a month without anything
    self.assertEqual(months[date(2026, 2, 1)].totals['content'], 3)
    self.assertEqual(months[date(2026, 3, 1)].added, {'content': 1, 'people': 1, 'events': 0, 'transcripts': 0})
    self.assertEqual(data['periods'][-1].totals['content'], 4)

  def test_only_what_the_viewer_may_see(self):
    from .growth import growth
    self.item('Gedeeld', date(2026, 1, 10))
    self.item('Privé', date(2026, 1, 11), visibility='q')                  # the editor's own
    self.added(self.person('Buiten', family_connection='outsider'), date(2026, 1, 12))   # not family
    for user, expected in ((self.editor, 2), (self.reader, 1)):
      data = growth(self.request(user), today=date(2026, 2, 1))
      self.assertEqual(data['periods'][-1].totals['content'], expected)
      self.assertEqual(data['periods'][-1].totals['people'], 0)
      self.assertEqual(data['periods'][-1].totals['content'], blocks.numbers(self.request(user))['content'])   # the tile

  def test_transcripts_as_their_item(self):
    from content.models import Transcript
    from .growth import growth
    shared, private = self.item('Brief', date(2026, 1, 10)), self.item('Dagboek', date(2026, 1, 10), visibility='q')
    for item in (shared, private):
      self.added(Transcript.objects.create(content=item, kind='original', language='nl', text='...'), date(2026, 2, 3))
    for user, expected in ((self.editor, 2), (self.reader, 1)):
      self.assertEqual(growth(self.request(user), today=date(2026, 3, 1))['periods'][-1].totals['transcripts'], expected)

  def test_no_line_while_there_is_nothing(self):
    """A kind starts where its first record came in - no line along zero;
    one with nothing at all has no line."""
    from .growth import chart, growth
    self.item('Oud', date(2024, 1, 10))
    self.added(self.person('Anna'), date(2025, 6, 1))
    data = growth(self.request(self.editor), today=date(2026, 3, 1))
    lines = {line['series'].key: line for line in chart(data, lambda period: None)['lines']}
    self.assertEqual(set(lines), {'content', 'people'})                   # no events, no transcripts
    self.assertTrue(lines['people']['path'].startswith('M'))
    self.assertNotIn('M44.0', lines['people']['path'])                     # not from the left edge
    self.assertRegex(lines['people']['path'], r'^M[\d.]+,284\.0V')         # but rising from zero where it starts

  def test_the_page(self):
    from .growth import growth
    self.assertEqual(Client().get('/dashboard/growth/').status_code, 302)  # signed in only
    self.assertIsNone(growth(self.request(self.reader)))                   # nothing yet
    client = Client()
    self.reader.save()
    client.force_login(self.reader)
    self.assertContains(client.get('/dashboard/growth/'), 'Nothing in the archive yet.')
    self.item('Foto', date(2026, 1, 10))
    html = client.get('/dashboard/growth/', HTTP_ACCEPT_LANGUAGE='nl').content.decode().replace('"', '')
    self.assertIn('class=growth__chart', html)
    self.assertNotRegex(html, r'(x|y|width|height)=\d+,\d')                # coordinates never with a decimal comma
    html = client.get('/dashboard/growth/?from=2026-01&to=2026-01').content.decode().replace('"', '')
    self.assertIn('by day', html)
    self.assertNotIn('Click a bar', html)
    self.assertNotIn('a class=growth__column', html)                        # a day doesn't zoom further
    self.assertIn('g class=growth__column', html)
    self.item('Ouder', date(2024, 6, 1))                                  # a period starts at the first record at most
    html = client.get('/dashboard/growth/?from=2025-01&to=2026-01').content.decode().replace('"', '')
    self.assertIn('<a href=?from=2026-01-05&to=2026-01-11', html.replace('&amp;', '&'))   # a week zooms to its days
    self.assertEqual(client.get('/dashboard/growth/?from=nonsense').status_code, 200)


class AddedFilterTests(GrowthTests):
  """What was added in a period, on the lists (core/filters/added.py - cmnsd's
  range filter on date_created) - the links from the chart."""

  def setUp(self):
    super().setUp()
    self.client = Client()
    self.reader.save()
    self.client.force_login(self.reader)

  def test_the_period_named(self):
    from core.filters.added import period_name
    self.assertEqual(period_name(date(2026, 10, 6), date(2026, 10, 7)), '6 October 2026')
    self.assertEqual(period_name(date(2026, 10, 1), date(2026, 11, 1)), 'October 2026')
    self.assertEqual(period_name(date(2026, 10, 5), date(2026, 10, 12)), '5 – 11 October 2026')
    self.assertEqual(period_name(date(2026, 9, 28), date(2026, 10, 5)), '28 September 2026 – 4 October 2026')
    self.assertEqual(period_name(date(2026, 10, 6), None), 'since 6 October 2026')

  def test_items_people_and_events(self):
    self.item('Oktober', date(2026, 10, 12))
    self.item('November', date(2026, 11, 1))
    self.added(self.person('Anna'), date(2026, 10, 3))
    self.added(self.person('Bert'), date(2026, 9, 30))
    self.added(self.event('birth', [self.person('Cor')], date(1900, 1, 1), 1900), date(2026, 10, 20))
    october = 'date_created__gte=2026-10-01&date_created__lt=2026-11-01'
    html = self.client.get(f'/content/?{october}').content.decode()
    self.assertIn('Oktober', html)
    self.assertNotIn('November', html)
    self.assertIn('added October 2026', html)
    self.assertIn('date_created__lt', html)                                 # carried by the search form
    html = self.client.get(f'/people/?{october}').content.decode()
    self.assertIn('Anna', html)
    self.assertNotIn('Bert', html)
    html = self.client.get(f'/events/?kind=all&{october}').content.decode()
    self.assertIn('Cor', html)
    html = self.client.get('/events/?kind=all&date_created__gte=2026-11-01').content.decode()
    self.assertNotIn('Cor', html)
    self.assertNotIn('filter-chip', self.client.get('/content/').content.decode())

  def test_linked_from_the_chart(self):
    self.item('Oud', date(2024, 1, 1))
    self.item('Oktober', date(2026, 10, 12))
    self.added(self.event('birth', [self.person('Cor')], date(1900, 1, 1), 1900), date(2026, 10, 20))
    html = self.client.get('/dashboard/growth/?from=2026-10&to=2026-10').content.decode().replace('&amp;', '&')
    self.assertIn('/content/?date_created__gte=2026-10-01&date_created__lt=2026-11-01', html)   # the period
    self.assertIn('/content/?date_created__gte=2026-10-12&date_created__lt=2026-10-13', html)   # its day, in the table
    self.assertIn('/events/?kind=all&date_created__gte=2026-10-01', html)   # every kind, not only historical
    self.assertNotIn('/people/?date_created', html)                         # none added: no link


class GrowthPresetTests(TestCase):
  """The stretches above the chart (growth.presets)."""

  def test_last_60_days_by_day(self):
    from .growth import DAY, parse_bound, presets, step_for
    offered = {str(label): f for label, f, _t in presets(date(2026, 1, 1), today=date(2026, 12, 21))}
    self.assertEqual(offered['last 60 days'], '2026-10-23')               # today included
    self.assertEqual(step_for(parse_bound(offered['last 60 days']), date(2026, 12, 21)), DAY)


class GrowthByKindTests(GrowthTests):
  """?by=kind: the items by kind group, over the same timeline."""

  def test_groups(self):
    from .growth import growth
    self.item('Oud', date(2024, 1, 10), kind='photo')
    self.item('Brief', date(2026, 10, 20), kind='document')
    self.item('Schilderij', date(2026, 10, 21), kind='artwork')
    self.item('Plaat', date(2026, 10, 22), kind='recording')
    data = growth(self.request(self.editor), today=date(2026, 12, 1), by='kind')
    self.assertEqual(data['start'], date(2024, 1, 1))                     # from the first item, by month
    self.assertEqual([s.key for s in data['series']], ['documents', 'photos', 'artworks', 'books', 'other'])
    self.assertEqual(data['periods'][-1].totals, {'documents': 1, 'photos': 1, 'artworks': 1, 'books': 0, 'other': 1})

  def test_the_page(self):
    self.item('Oud', date(2024, 1, 10), kind='photo')
    self.item('Brief', date(2026, 10, 20), kind='document')
    client = Client()
    self.reader.save()
    client.force_login(self.reader)
    html = client.get('/dashboard/growth/?by=kind').content.decode().replace('&amp;', '&').replace('"', '')
    self.assertIn('Documents', html)
    self.assertIn('href=?by=kind&from=', html)                            # the presets stay in this view
    html = client.get('/dashboard/growth/?by=kind&from=2026-10&to=2026-10').content.decode().replace('&amp;', '&')
    self.assertIn('/content/?kind=document&date_created__gte=2026-10-20&date_created__lt=2026-10-21', html)


class GrowthByEventKindTests(GrowthTests):
  """?by=events: the events by kind group, over the same timeline."""

  def event(self, kind, day):
    from events.models import Event
    return self.added(Event.objects.create(kind=kind, year=1900, user=self.editor, status='p'), day)

  def test_groups(self):
    from .growth import growth
    for kind in ('birth', 'birth', 'death', 'marriage', 'historical', 'residence', 'engagement'):
      self.event(kind, date(2026, 10, 20))
    data = growth(self.request(self.editor), today=date(2026, 12, 1), by='events')
    self.assertEqual([s.key for s in data['series']], ['births', 'deaths', 'marriages', 'history', 'other'])
    self.assertEqual(data['periods'][-1].totals, {'births': 2, 'deaths': 1, 'marriages': 1, 'history': 1, 'other': 2})

  def test_the_page(self):
    self.event('birth', date(2026, 10, 20))
    self.event('residence', date(2026, 10, 20))
    client = Client()
    self.reader.save()
    client.force_login(self.reader)
    html = client.get('/dashboard/growth/?by=events').content.decode().replace('&amp;', '&').replace('"', '')
    self.assertIn('Births', html)
    self.assertIn('aria-current=page>Events by kind', html)
    html = client.get('/dashboard/growth/?by=events&from=2026-10&to=2026-10').content.decode().replace('&amp;', '&')
    self.assertIn('/events/?kind=birth&date_created__gte=2026-10-20&date_created__lt=2026-10-21', html)
    self.assertIn('/events/?kind=all&date_created__gte=2026-10-20&date_created__lt=2026-10-21', html)   # other: every kind
    self.assertEqual(client.get('/dashboard/growth/image.svg?by=events').status_code, 200)


class GrowthImageTests(GrowthTests):
  """dashboard/growth/image.svg - the view shown, square and light, to share."""

  def test_the_image(self):
    self.item('Oud', date(2024, 1, 10))
    self.item('Brief', date(2026, 10, 20), kind='document')
    self.assertEqual(Client().get('/dashboard/growth/image.svg').status_code, 302)   # signed in only
    client = Client()
    self.reader.save()
    client.force_login(self.reader)
    response = client.get('/dashboard/growth/image.svg?by=kind&from=2026-10', HTTP_ACCEPT_LANGUAGE='nl')
    self.assertEqual(response['Content-Type'], 'image/svg+xml')
    svg = response.content.decode()
    self.assertTrue(svg.startswith('<?xml'))
    self.assertIn('width="1080" height="1080"', svg)
    self.assertIn('Documenten', svg)
    self.assertIn('stukken per soort', svg)
    self.assertNotIn('<a ', svg)                                          # no links in an image
    self.assertNotIn('var(--', svg)                                       # its own colours
    self.assertNotRegex(svg, r'(x|y|width|height)="\d+,\d')                # never a decimal comma
    from xml.dom import minidom
    minidom.parseString(response.content)                                  # well-formed
    page = client.get('/dashboard/growth/?by=kind&from=2026-10').content.decode().replace('&amp;', '&').replace('"', '')
    self.assertIn('data-src=/dashboard/growth/image.svg?by=kind&from=2026-10', page)   # the view shown

  def test_each_panel(self):
    """?panel=totals or added: that panel alone, the view's period kept."""
    self.item('Oud', date(2024, 1, 10))
    self.item('Brief', date(2026, 10, 20), kind='document')
    client = Client()
    self.reader.save()
    client.force_login(self.reader)
    page = client.get('/dashboard/growth/?by=kind&from=2026-10').content.decode().replace('&amp;', '&').replace('"', '')
    self.assertIn('data-src=/dashboard/growth/image.svg?by=kind&from=2026-10&panel=added', page)
    self.assertIn('data-src=/dashboard/growth/image.svg?panel=totals', client.get('/dashboard/growth/').content.decode().replace('"', ''))
    totals = client.get('/dashboard/growth/image.svg?panel=totals').content.decode()
    self.assertIn('IN THE ARCHIVE', totals)
    self.assertNotIn('ADDED PER', totals)
    added = client.get('/dashboard/growth/image.svg?panel=added').content.decode()
    self.assertIn('ADDED PER', added)
    self.assertNotIn('IN THE ARCHIVE', added)
    self.assertNotIn('class="line"', added)
    from xml.dom import minidom
    minidom.parseString(added.encode())


class GrowthByDateTests(GrowthTests):
  """?by=date: items by their own date and events by when they happened,
  per decade - books left out, the chart from the first dated item."""

  def event(self, kind, year):
    from events.models import Event
    return Event.objects.create(kind=kind, year=year, user=self.editor, status='p')

  def test_per_decade(self):
    from .growth import by_date
    today = date(2026, 12, 1)
    self.item('Brief', today, kind='document', year=1913)
    self.item('Foto', today, kind='photo', year=1918)
    self.item('Schilderij', today, kind='artwork', year=1932)
    self.item('Roman', today, kind='book', year=2010)        # published: left out
    self.item('Zonder jaar', today, kind='document')
    self.event('birth', 1650)                                 # before the first item
    self.event('birth', 1911)
    self.event('marriage', 1935)
    self.event('residence', 1936)
    data = by_date(self.request(self.editor))
    self.assertEqual(data['decades'][0].start, 1650)          # the table: everything
    self.assertEqual([d.start for d in data['shown']], [1910, 1920, 1930])
    self.assertEqual(data['earlier'], {'events': 1, 'from': 1650})
    self.assertEqual(data['shown'][0].items, {'documents': 1, 'photos': 1, 'artworks': 0, 'other': 0})
    self.assertEqual(data['shown'][2].events, {'births': 0, 'deaths': 0, 'marriages': 1, 'other': 1})
    self.assertEqual(data['undated']['items'], 1)
    self.assertEqual(data['books'], 1)

  def test_the_page(self):
    self.item('Brief', date(2026, 12, 1), kind='document', year=1913)
    self.event('birth', 1911)
    client = Client()
    self.reader.save()
    client.force_login(self.reader)
    html = client.get('/dashboard/growth/?by=date').content.decode()
    self.assertIn('1910 – 1919', html)
    self.assertIn('By date', html)
    self.assertIn('/dashboard/growth/image.svg?by=date', html)            # download as image
    image = client.get('/dashboard/growth/image.svg?by=date')
    self.assertEqual(image['Content-Type'], 'image/svg+xml')
    svg = image.content.decode()
    self.assertIn('FAMILY MEMBERS ALIVE', svg)
    self.assertIn('width="1080" height="1080"', svg)
    # Each panel on its own, too.
    self.assertIn('image.svg?by=date&panel=alive', html.replace('&amp;', '&'))
    svg = client.get('/dashboard/growth/image.svg?by=date&panel=events').content.decode()
    self.assertIn('EVENTS, BY WHEN THEY HAPPENED', svg)
    self.assertNotIn('FAMILY MEMBERS ALIVE', svg)

  def test_nothing_dated(self):
    client = Client()
    self.reader.save()
    client.force_login(self.reader)
    self.assertIn('Nothing with a date yet', client.get('/dashboard/growth/?by=date').content.decode())

  def test_alive(self):
    """Alive from birth to death; without a death to today, at most a
    hundred years; dead without a year up to their last dated event; no
    birth year: not counted. Family only."""
    from events.models import Event
    from people.models import Person
    from .growth import alive_per_decade
    def person(name, **fields):
      return Person.objects.create(given_name=name, user=self.editor, status='p', visibility='c', family_connection='family', **fields)
    def life(who, kind, year):
      event = self.event(kind, year)
      event.people.add(who)
    anna, bram, cor, dirk, eef = (person(n) for n in ('Anna', 'Bram', 'Cor', 'Dirk', 'Eef'))
    life(anna, 'birth', 1901); life(anna, 'death', 1925)
    life(bram, 'birth', 1990)                                  # living: to today
    life(cor, 'birth', 1850)                                   # no death, long ago: a hundred years
    life(dirk, 'birth', 1900); life(dirk, 'death', None); life(dirk, 'marriage', 1928)
    life(eef, 'death', 1950)                                   # no birth year
    outsider = Person.objects.create(given_name='Fien', user=self.editor, status='p', visibility='c', family_connection='outsider')
    life(outsider, 'birth', 1901)
    alive, unborn = alive_per_decade(Person.objects.filter(family_connection='family'), Event.objects.all(), today=date(2026, 12, 1))
    self.assertEqual(alive[1900], 3)          # Anna, Cor, Dirk - not Fien
    self.assertEqual(alive[1920], 3)          # Anna to 1925, Dirk to his marriage, Cor
    self.assertEqual(alive[1930], 1)          # Cor
    self.assertEqual(alive[1950], 1)          # Cor's hundredth year
    self.assertEqual(alive[1960], 0)
    self.assertEqual(alive[2020], 1)          # Bram
    self.assertEqual(unborn, 1)               # Eef
