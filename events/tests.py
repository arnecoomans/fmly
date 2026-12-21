from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import RequestFactory, TestCase

from events.models import Event
from people.models import Person


class DateQualifierTests(TestCase):
  """PartialDateMixin.date_qualifier - exact / circa / before / after."""

  def event(self, **fields):
    user, _ = get_user_model().objects.get_or_create(username='owner')
    return Event.objects.create(kind=Event.Kind.BIRTH, user=user, **fields)

  def test_display(self):
    cases = [
      (dict(year=1968, month=7, day=5), '5 Jul 1968'),
      (dict(year=1968, month=7), 'Jul 1968'),
      (dict(year=1968), '1968'),
      (dict(year=1950, date_qualifier='circa'), 'ca. 1950'),
      (dict(year=1950, month=3, date_qualifier='before'), 'before Mar 1950'),
      (dict(year=1943, date_qualifier='after'), 'after 1943'),
      (dict(), ''),
    ]
    for fields, expected in cases:
      self.assertEqual(self.event(**fields).partial_date_display(), expected, fields)

  def test_weekday_only_for_exact_complete_dates(self):
    self.assertIsNotNone(self.event(year=1943, month=1, day=6).calendar_date())
    self.assertIsNone(self.event(year=1943, month=1, day=6, date_qualifier='circa').calendar_date())
    self.assertIsNone(self.event(year=1943, month=1).calendar_date())

  def test_no_weekday_before_the_calendar_switch(self):
    before = self.event(year=1701, month=5, day=11)
    self.assertTrue(before.calendar_unsure())
    self.assertIsNone(before.calendar_date())
    since = self.event(year=1701, month=5, day=12)
    self.assertFalse(since.calendar_unsure())
    self.assertIsNotNone(since.calendar_date())
    # Without a day there's no day to be off.
    self.assertFalse(self.event(year=1650, month=3).calendar_unsure())
    self.assertFalse(self.event(year=1650).calendar_unsure())

  def test_date_shows_an_info_icon_instead_of_a_weekday(self):
    from django.template.loader import render_to_string
    old = render_to_string('event/_date.html', {'event': self.event(year=1650, month=3, day=4)})
    self.assertIn('bi-info-circle', old)
    self.assertIn('4 Mar 1650', old)
    self.assertNotIn('Friday', old)
    new = render_to_string('event/_date.html', {'event': self.event(year=1968, month=7, day=5)})
    self.assertIn('Friday 5 Jul 1968', ' '.join(new.split()))
    self.assertNotIn('bi-info-circle', new)

  def test_person_page_shows_year_only_and_qualified_birth(self):
    user = get_user_model().objects.create(username='viewer')
    person = Person.objects.create(given_name='Pieter', user=user, status='p', visibility='p')
    birth = self.event(year=1880, date_qualifier='circa')
    birth.people.add(person)
    html = self.client.get(person.get_absolute_url(), follow=True).content.decode()
    self.assertIn('ca. 1880', html)


class LifespanQualifierTests(TestCase):
  def test_lifespan_shows_qualifiers(self):
    from django.template.loader import render_to_string
    from django.test import RequestFactory
    user = get_user_model().objects.create(username='viewer')
    person = Person.objects.create(given_name='Pieter', user=user, status='p', visibility='p')
    for kind, year, qualifier in ((Event.Kind.BIRTH, 1880, 'circa'), (Event.Kind.DEATH, 1918, 'after')):
      Event.objects.create(kind=kind, year=year, date_qualifier=qualifier, user=user).people.add(person)
    request = RequestFactory().get('/')
    request.user = user
    html = render_to_string('person/functions/get_full_name.html', {'person': person, 'lifespan': True, 'request': request})
    self.assertIn('(ca. 1880–after 1918)', ' '.join(html.split()))


class EventVisibilityTests(TestCase):
  """Events have no visibility of their own: visible when at least one of
  their people is visible to the viewer (or they have no people), with the
  people the viewer may not see obfuscated (Event.display_for) - in the
  API, its search, and on person pages."""

  def setUp(self):
    from django.contrib.auth import get_user_model
    from people.models import Person
    self.member = get_user_model().objects.create(username='member')
    self.member.save()
    self.other = get_user_model().objects.create(username='other')
    self.eric = Person.objects.create(given_name='Eric', last_name='Coomans', user=self.member, status='p', visibility='p')
    self.secret = Person.objects.create(given_name='Geheime', last_name='Partner', user=self.other, status='p', visibility='q')
    self.marriage = Event.objects.create(kind=Event.Kind.MARRIAGE, year=1968, user=self.member)
    self.marriage.people.add(self.eric, self.secret)
    self.hidden = Event.objects.create(kind=Event.Kind.BIRTH, year=1950, user=self.other)
    self.hidden.people.add(self.secret)
    self.general = Event.objects.create(kind=Event.Kind.HISTORICAL, title='Opening Suezkanaal', year=1869, user=self.member)

  def api(self, url, client=None):
    from django.test import Client
    return (client or Client()).get(url).json()

  def test_visible_when_one_person_is_and_hidden_people_obfuscated(self):
    data = self.api('/api/event/')
    names = [r['name'] for r in data['results']]
    self.assertEqual(data['count'], 2)                               # marriage + general, not the hidden birth
    self.assertIn('marriage of Eric Coomans, G… P… (1968)', names)
    self.assertNotIn('Geheime', ' '.join(names))
    summary = self.api(f'/api/event/{self.marriage.token}/summary/')
    self.assertNotIn('Geheime', str(summary))

  def test_hidden_event_404s(self):
    from django.test import Client
    self.assertEqual(Client().get(f'/api/event/{self.hidden.token}/summary/').status_code, 404)

  def test_search_by_visible_names_only(self):
    self.assertEqual(self.api('/api/event/?q=eric')['count'], 1)
    self.assertEqual(self.api('/api/event/?q=geheime')['count'], 0)  # a hidden name finds nothing
    self.assertEqual(self.api('/api/event/?q=1869')['count'], 1)

  def test_person_page_obfuscates_the_hidden_spouse(self):
    from django.test import Client
    html = Client().get(self.eric.get_absolute_url()).content.decode()
    self.assertIn('G… P…', html)
    self.assertNotIn('Geheime', html)


class EventOverviewTests(TestCase):
  """/events/ (EventListView): historical by default, by decade; ?kind= for
  another kind or all; only what the viewer may see."""

  def setUp(self):
    self.user = get_user_model().objects.create(username='viewer')
    self.user.save()
    from people.models import Person
    self.shown = Person.objects.create(given_name='Corry', user=self.user, status='p', visibility='c')
    self.hidden = Person.objects.create(given_name='Verborgen', user=get_user_model().objects.create(username='other'), status='p', visibility='q')
    Event.objects.create(kind=Event.Kind.HISTORICAL, title='Inval Japan', year=1942, user=self.user)
    Event.objects.create(kind=Event.Kind.HISTORICAL, title='Opening Suezkanaal', year=1869, user=self.user)
    Event.objects.create(kind=Event.Kind.BIRTH, year=1917, user=self.user).people.add(self.shown)
    Event.objects.create(kind=Event.Kind.BIRTH, year=1920, user=self.user).people.add(self.hidden)
    self.client.force_login(self.user)

  def html(self, query=''):
    return self.client.get(f'/events/{query}').content.decode()

  def test_historical_by_decade(self):
    html = self.html()
    self.assertLess(html.index('1860s'), html.index('1940s'))
    self.assertIn('Inval Japan', html)
    self.assertNotIn('Corry', html)                            # a birth: not historical

  def test_all_and_kinds(self):
    self.assertIn('Corry', self.html('?kind=all'))
    self.assertNotIn('Verborgen', self.html('?kind=all'))      # a hidden person's birth isn't there at all
    births = self.html('?kind=birth')
    self.assertIn('Corry', births)
    self.assertNotIn('Inval Japan', births)
    self.assertIn('Inval Japan', self.html('?kind=nonsense'))  # unknown: the default

  def test_pill_counts_are_events(self):
    marriage = Event.objects.create(kind=Event.Kind.MARRIAGE, year=1941, user=self.user)
    from people.models import Person
    marriage.people.add(self.shown, Person.objects.create(given_name='Eddie', user=self.user, status='p', visibility='c'))
    html = self.html().replace('"', '')
    self.assertIn('Marriages 1</a>', html)                     # two people, one event
    self.assertIn('Historical 2</a>', html)

  def test_divorce(self):
    """A divorce is an event of both people: in the list with its own pill
    and symbol, and in each of their timelines - why a partner is gone
    while still alive."""
    from people.models import Person
    from people.timeline import life_timeline
    eddie = Person.objects.create(given_name='Eddie', user=self.user, status='p', visibility='c')
    divorce = Event.objects.create(kind=Event.Kind.DIVORCE, year=1934, month=10, user=self.user)
    divorce.people.add(self.shown, eddie)
    html = self.html('?kind=divorce').replace('"', '')
    self.assertIn('Divorces 1</a>', html)
    self.assertIn('⚮', html)
    self.assertIn('Corry', html)
    request = RequestFactory().get('/')
    request.user = self.user
    for person in (self.shown, eddie):
      self.assertIn(divorce, [entry.event for entry in life_timeline(person, request)])

  def test_revoked_struck_through_for_staff(self):
    revoked = Event.objects.create(kind=Event.Kind.HISTORICAL, title='Ingetrokken', year=1950, user=self.user, status='r')
    self.assertNotIn('Ingetrokken', self.html())                                # not staff: not there at all
    self.user.is_staff = True
    self.user.save()
    html = self.html().replace('"', '')
    self.assertIn('<s title=Revoked>Ingetrokken</s>', html)
    self.assertIn('event--revoked', html)
    self.assertNotIn('<s title=Revoked>Inval Japan', html)                     # published: as it is

  def test_in_the_menu(self):
    self.assertIn('href="/events/"', self.html().replace('href=/events/', 'href="/events/"'))


class EventEditingTests(TestCase):
  """An event's page and editing (Event.api_edit_forms, relations, the
  create dialog), and deleting as a status."""

  def setUp(self):
    from django.contrib.auth.models import Permission
    from django.test import Client
    from people.models import Person
    self.editor = get_user_model().objects.create(username='editor')
    for codename in ('add_event', 'change_event', 'delete_event', 'change_person'):
      self.editor.user_permissions.add(Permission.objects.get(codename=codename))
    self.editor.save()
    self.client = Client()
    self.client.force_login(self.editor)
    self.client.post('/ui/edit/', {'on': '1', 'next': '/'})
    self.person = Person.objects.create(given_name='Corry', user=self.editor, status='p', visibility='c')
    self.birth = Event.objects.create(kind=Event.Kind.BIRTH, year=1917, user=self.editor)
    self.birth.people.add(self.person)
    self.history = Event.objects.create(kind=Event.Kind.HISTORICAL, title='Inval Japan', year=1942, user=self.editor)

  def save(self, event, block, **fields):
    event.refresh_from_db()
    data = {'_modified': event.date_modified.isoformat(), **{f'{block}-{k}': v for k, v in fields.items()}}
    return self.client.post(f'/api/event/{event.token}/form/{block}/', data)

  def test_page(self):
    from django.test import Client
    html = self.client.get(self.history.get_absolute_url()).content.decode().replace('"', '')
    for block in ('what', 'date', 'description', 'status'):
      self.assertIn(f'data-cmnsd-edit-name={block} ', html)
    self.assertEqual(Client().get(self.history.get_absolute_url()).status_code, 200)   # historical: public
    self.assertEqual(Client().get(self.birth.get_absolute_url()).status_code, 404)     # through a signed-in-only person

  def test_a_year_needed_but_for_a_birth_or_death(self):
    self.assertEqual(self.new(year='').status_code, 400)                          # would vanish from the timeline
    self.assertFalse(Event.objects.filter(title='Feest').exists())
    self.assertEqual(self.new(year='', date_qualifier='circa').status_code, 400)   # ca. needs its guess
    self.assertEqual(self.client.post('/api/event/new/', {'kind': 'death', 'date_qualifier': 'exact'}).status_code, 200)   # a death may be undated
    marriage = Event.objects.create(kind=Event.Kind.MARRIAGE, year=1940, user=self.editor)
    self.assertEqual(self.save(marriage, 'date', date_qualifier='exact', year='').status_code, 400)   # nor by editing
    marriage.refresh_from_db()
    self.assertEqual(marriage.year, 1940)
    self.assertEqual(self.save(self.birth, 'date', date_qualifier='exact', year='').status_code, 200)
    self.assertEqual(self.save(self.birth, 'what', kind='other', title='Verhuizing').status_code, 400)   # undated, it can't become another kind

  def test_cards_link_to_the_page(self):
    html = self.client.get('/events/').content.decode().replace('"', '')
    self.assertIn(f'href={self.history.get_absolute_url()}>Inval Japan</a>', html)

  def test_what_needs_a_label_for_other(self):
    self.assertEqual(self.save(self.history, 'what', kind='other', title='').status_code, 400)
    self.assertEqual(self.save(self.history, 'what', kind='other', title='Bezetting').status_code, 200)
    self.assertEqual(Event.objects.get(pk=self.history.pk).label(), 'Bezetting')

  def test_create_with_a_person(self):
    response = self.client.post('/api/event/new/', {
      'kind': 'marriage', 'date_qualifier': 'exact', 'year': '1941', 'month': '3', 'day': '12', 'person': self.person.token,
    })
    self.assertEqual(response.status_code, 200)
    event = Event.objects.get(kind='marriage')
    self.assertEqual((list(event.people.all()), event.status), ([self.person], 'p'))
    self.assertEqual(response.json()['created']['url'], event.get_absolute_url())

  def family(self):
    """Corry's wife and son, and an outsider - with their relations."""
    from people.models import Person, PersonRelation
    make = lambda name, gender: Person.objects.create(given_name=name, gender=gender, user=self.editor, status='p', visibility='c')
    wife, son, other = make('Jacoba', 'f'), make('Bob', 'm'), make('Willem', 'm')
    PersonRelation.objects.create(person_from=self.person, person_to=wife, relation_type='partner')
    PersonRelation.objects.create(person_from=self.person, person_to=son, relation_type='parent')
    return wife, son, other

  def new(self, **fields):
    data = {'kind': 'other', 'title': 'Feest', 'date_qualifier': 'exact', 'year': '1950', 'person': self.person.token, **fields}
    return self.client.post('/api/event/new/', data)

  def test_one_title_field_hidden_for_kinds_that_name_themselves(self):
    """Title and own label are one field now; the new-event dialog marks it
    so components.css can hide it for birth/death/marriage/divorce, and a
    title sent for those kinds isn't kept."""
    html = self.client.get(f'/api/event/new/?person={self.person.token}').json()['html'].replace('"', '')
    self.assertIn('edit-form__field edit-form__field--title', html)
    self.assertNotIn('kind_freetext', html)
    self.new(kind='birth', title='Geboorte in Batavia')
    self.assertFalse(Event.objects.filter(title='Geboorte in Batavia').exists())   # made, without the title
    self.assertEqual(self.new(kind='other', title='').status_code, 400)   # 'other' says what it was

  def test_new_event_place_says_unknown_only_after_removing(self):
    html = self.client.get(f'/api/event/new/?person={self.person.token}').json()['html'].replace('"', '')
    self.assertRegex(html, r'class=picker__chosen-empty data-picker-empty hidden>unknown')
    self.assertRegex(html, r'data-picker-clear hidden[ >]')            # nothing chosen: no "remove"

  def test_documented_by_one_item(self):
    from content.models import Content
    item = Content.objects.create(name='Trouwakte', kind='document', user=self.editor, status='p', visibility='c')
    html = self.client.get(f'/api/event/new/?person={self.person.token}&content={item.token}').json()['html']
    self.assertIn('Trouwakte', html)                                          # prefilled (?content=)
    self.new(content=item.token)
    self.assertEqual(list(Event.objects.get(title='Feest').content.all()), [item])

  def test_documented_by_only_what_you_may_see(self):
    from content.models import Content
    hidden = Content.objects.create(name='Geheim', user=get_user_model().objects.create(username='owner'), status='p', visibility='q')
    self.assertEqual(self.new(content=hidden.token).status_code, 400)
    self.assertFalse(Event.objects.filter(title='Feest').exists())

  def test_no_documented_by_from_an_items_page(self):
    html = self.client.get('/api/event/new/?from_content=1').json()['html']
    self.assertNotIn('documented by', html.lower())

  def test_create_offers_the_family_and_anyone(self):
    wife, son, _other = self.family()
    html = self.client.get(f'/api/event/new/?person={self.person.token}').json()['html'].replace('"', '')
    self.assertLess(html.index('Jacoba'), html.index('Bob'))                    # partners first
    self.assertIn('(wife)', html)
    self.assertIn('(son)', html)
    self.assertIn('data-cmnsd-picker=person', html)                            # someone else
    self.assertIn('event-form__partner-hint', html)
    html = self.client.get('/api/event/new/').json()['html'].replace('"', '')   # from the events page: the picker only
    self.assertNotIn('toggle-choices', html)
    self.assertIn('data-cmnsd-picker=person', html)

  def test_create_with_people(self):
    wife, son, other = self.family()
    self.assertEqual(self.new(with_people=[wife.token, son.token], other_person=other.token).status_code, 200)
    event = Event.objects.get(title='Feest')
    self.assertEqual(set(event.people.all()), {self.person, wife, son, other})
    self.assertNotIn(other, self.person.get_partners())                         # not a marriage: no partner link

  def test_marriage_links_a_new_partner(self):
    wife, son, other = self.family()
    self.new(kind='marriage', other_person=other.token)       # a first marriage, not linked yet
    self.assertEqual(set(Event.objects.get(kind='marriage').people.all()), {self.person, other})
    self.assertEqual(set(self.person.get_partners()), {wife, other})
    self.new(kind='divorce', with_people=[wife.token])        # already a partner: nothing to link
    self.assertEqual(len(self.person.get_partners()), 2)

  def test_a_refused_partner_link_keeps_the_event(self):
    wife, son, other = self.family()
    response = self.new(kind='marriage', with_people=[son.token])   # a child can't be a partner
    self.assertEqual(response.status_code, 200)
    self.assertEqual(set(Event.objects.get(kind='marriage').people.all()), {self.person, son})
    self.assertNotIn(son, self.person.get_partners())
    self.assertIn("wasn't linked as a partner", ' '.join(m['text'] for m in response.json()['messages']))

  def test_suggested_content_from_its_people(self):
    import json
    from content.models import Content
    from events.views.EventDetailView import suggested_content
    from django.test import RequestFactory
    marriage = Event.objects.create(kind=Event.Kind.MARRIAGE, year=1941, user=self.editor)
    marriage.people.add(self.person)
    make = lambda name, year=None, **f: Content.objects.create(name=name, year=year, kind='document', user=f.pop('user', self.editor), status='p', visibility=f.pop('visibility', 'c'))
    near, far, undated, linked = make('Trouwakte', 1941), make('Diploma', 1935), make('Brief'), make('Aankondiging', 1941)
    hidden = make('Geheim', 1941, visibility='q', user=get_user_model().objects.create(username='other'))
    elsewhere = make('Krant', 1941)                                                     # not with Corry
    for item in (near, far, undated, linked, hidden):
      item.people.add(self.person)
    linked.events.add(marriage)
    request = RequestFactory().get('/')
    request.user = self.editor
    marriage.visible_content = [linked]
    self.assertEqual(suggested_content(marriage, request), [near, far, undated])         # closest in date first, undated last
    html = self.client.get(marriage.get_absolute_url()).content.decode().replace('"', '')
    self.assertIn('event-page__suggestion', html)
    self.assertIn(f'value={near.token}', html)
    self.assertNotIn(f'value={elsewhere.token}', html)
    self.assertIn('data-cmnsd-picker=content', html)                                    # the search stays below
    post = self.client.post(f'/api/event/{marriage.token}/link/', json.dumps({'relation': 'content', 'token': near.token}), content_type='application/json')
    self.assertEqual(post.status_code, 200)
    self.assertIn(near, marriage.content.all())
    marriage.visible_content = [linked, near]
    self.assertEqual(suggested_content(marriage, request), [far, undated])               # linked: no longer suggested

  def test_no_suggestions_without_people(self):
    html = self.client.get(self.history.get_absolute_url()).content.decode().replace('"', '')
    self.assertNotIn('event-page__suggestion', html)
    self.assertIn('data-cmnsd-picker=content', html)

  def test_link_people_places_content(self):
    import json
    from content.models import Content
    item = Content.objects.create(name='Akte', kind='document', user=self.editor, status='p', visibility='c')
    post = lambda relation, **data: self.client.post(f'/api/event/{self.history.token}/link/', json.dumps({'relation': relation, **data}), content_type='application/json')
    self.assertEqual(post('people', token=self.person.token).status_code, 200)
    self.assertEqual(post('content', token=item.token).status_code, 200)
    self.assertIn(self.history, item.events.all())

  def test_deleted_is_gone_everywhere(self):
    self.save(self.birth, 'status', status='x')
    self.assertEqual(Event.objects.get(pk=self.birth.pk).status, 'x')
    self.assertIsNone(self.person.birth)                                    # not her birth any more
    self.assertEqual(self.client.get(self.birth.get_absolute_url()).status_code, 404)
    self.assertNotIn(self.birth.get_absolute_url(), self.client.get('/events/?kind=all').content.decode())


class EventPlacePickerTests(TestCase):
  """The place picker in the event dialog: a visible field (once), and a
  typed name makes a new place - or uses the one place of that name."""

  def setUp(self):
    from django.contrib.auth.models import Permission
    from django.test import Client
    self.user = get_user_model().objects.create(username='editor')
    for codename in ('add_event', 'add_place'):
      self.user.user_permissions.add(Permission.objects.get(codename=codename))
    self.user.save()
    self.client = Client()
    self.client.force_login(self.user)

  def create(self, **fields):
    data = {'kind': 'historical', 'title': 'Test', 'date_qualifier': 'exact', 'year': '1945', **fields}
    return self.client.post('/api/event/new/', data)

  def test_the_picker_is_shown_once_with_its_label(self):
    html = self.client.get('/api/event/new/').json()['html'].replace('"', '')
    self.assertEqual(html.count('data-cmnsd-picker=place'), 1)
    self.assertIn('data-picker-create=', html)

  def test_a_typed_name_makes_a_place(self):
    from places.models import Place
    self.assertEqual(self.create(**{'place__new': 'Semarang'}).status_code, 200)
    place = Place.objects.get(name='Semarang')
    self.assertEqual(list(Event.objects.get(title='Test').places.all()), [place])

  def test_an_existing_name_is_used_and_two_are_refused(self):
    from places.models import Place
    batavia = Place.objects.create(name='Batavia', user=self.user)
    self.create(**{'place__new': 'batavia'})
    self.assertEqual(Place.objects.filter(name__iexact='batavia').count(), 1)
    self.assertEqual(list(Event.objects.get(title='Test').places.all()), [batavia])
    Place.objects.create(name='Java', user=self.user)
    Place.objects.create(name='Java', user=self.user)
    self.assertEqual(self.create(title='Twee', **{'place__new': 'Java'}).status_code, 400)


class CalendarTests(TestCase):
  """events/calendar/ and events/anniversaries.py: a month of events by day -
  living people's birthdays for signed-in viewers only."""

  def setUp(self):
    from people.models import Person
    self.user = get_user_model().objects.create(username='viewer')
    self.user.save()
    self.client.force_login(self.user)
    self.deceased = Person.objects.create(given_name='Willem', user=self.user, status='p', visibility='c')
    self.living = Person.objects.create(given_name='Levend', user=self.user, status='p', visibility='c')
    self.make('death', self.deceased, 1932, 10, 6)
    self.make('birth', self.deceased, 1884, 10, 16)
    self.make('birth', self.living, 1990, 10, 16)
    self.make('marriage', self.deceased, 1909, 12, 30)

  def make(self, kind, person, year, month, day):
    event = Event.objects.create(kind=kind, year=year, month=month, day=day, user=self.user)
    event.people.add(person)
    return event

  def test_a_month_by_day(self):
    html = self.client.get('/events/calendar/?month=10').content.decode().replace('"', '')
    self.assertLess(html.index('id=day-6'), html.index('id=day-16'))
    self.assertIn('Willem', html)
    self.assertIn('Levend', html)                                          # signed in: a living person's birthday too
    from django.test import Client
    self.assertNotIn('Levend', Client().get('/events/calendar/?month=10').content.decode())   # signed out: not

  def test_coming_week_runs_into_january(self):
    from datetime import date, timedelta
    from django.test import RequestFactory
    from events.anniversaries import anniversaries
    request = RequestFactory().get('/')
    request.user = self.user
    january = self.make('death', self.deceased, 1933, 1, 2)
    days = [date(2026, 12, 29) + timedelta(days=n) for n in range(7)]
    events = anniversaries(request, days=days)
    self.assertEqual([(e.month, e.day) for e in events], [(12, 30), (1, 2)])
    self.assertIn(january, events)

  def test_bad_month_is_this_month(self):
    self.assertEqual(self.client.get('/events/calendar/?month=13').status_code, 200)
    self.assertEqual(self.client.get('/events/calendar/?month=x').status_code, 200)


class EventCommentTests(TestCase):
  """Comments on an event (CommentableMixin): on its page, in the comment
  list - named as the viewer may see it."""

  def test_comment_on_an_event(self):
    import json
    from people.models import Person
    from core.models import Comment
    user = get_user_model().objects.create(username='member')
    user.user_permissions.add(Permission.objects.get(codename='add_comment'))
    user.save()
    self.client.force_login(user)
    hidden = Person.objects.create(given_name='Verborgen', last_name='Persoon', user=get_user_model().objects.create(username='x'), status='p', visibility='q')
    shown = Person.objects.create(given_name='Corry', user=user, status='p', visibility='c')
    marriage = Event.objects.create(kind=Event.Kind.MARRIAGE, year=1941, user=user)
    marriage.people.add(shown, hidden)
    response = self.client.post(f'/api/event/{marriage.token}/add_comment/', json.dumps({'content': 'Mooie dag'}), content_type='application/json')
    self.assertEqual(response.status_code, 200)
    self.assertEqual(Comment.objects.get().target, marriage)
    self.assertContains(self.client.get(marriage.get_absolute_url()), 'Mooie dag')
    listing = self.client.get('/comments/').content.decode()
    self.assertIn('Mooie dag', listing)
    self.assertNotIn('Verborgen', listing)                                 # the event named as this viewer may see it
    self.assertNotIn('Verborgen', self.client.get('/').content.decode())  # the dashboard's conversation too


class EventDescriptionPrivacyTests(TestCase):
  """An event is visible through its people, but its description may say
  more than they do: signed out it's neither shown nor searched."""

  def setUp(self):
    self.user = get_user_model().objects.create(username='member')
    self.user.save()
    self.event = Event.objects.create(kind=Event.Kind.HISTORICAL, title='Inval Japan', year=1942, user=self.user,
                                      description='Overleden aan dysenterie in kamp Tjideng')

  def test_page_and_lists_hide_it_signed_out(self):
    from django.test import Client
    visitor = Client()
    for url in (self.event.get_absolute_url(), '/events/'):
      response = visitor.get(url)
      self.assertEqual(response.status_code, 200)
      self.assertContains(response, 'Inval Japan')                                   # the event itself: public
      self.assertNotContains(response, 'dysenterie')
    member = Client()
    member.force_login(self.user)
    self.assertContains(member.get(self.event.get_absolute_url()), 'dysenterie')
    self.assertContains(member.get('/events/'), 'dysenterie')

  def test_search_skips_it_signed_out(self):
    from django.test import Client
    count = lambda client: client.get('/api/event/', {'q': 'dysenterie'}).json().get('count')
    self.assertEqual(count(Client()), 0)                                             # a match would give the word away
    member = Client()
    member.force_login(self.user)
    self.assertEqual(count(member), 1)
    self.assertEqual(Client().get('/api/event/', {'q': 'Japan'}).json().get('count'), 1)   # the title still finds it


class CareerAndEngagementKindTests(TestCase):
  """Engagement names itself, as a marriage; an appointment or a
  discharge keeps its title - the position is in it."""

  def setUp(self):
    self.user = get_user_model().objects.create(username='kinds')

  def test_engagement_names_itself(self):
    event = Event(kind=Event.Kind.ENGAGEMENT, title='Verloofd', user=self.user)
    event.clean()
    self.assertEqual(event.title, '')
    self.assertEqual(event.label(), 'Engagement')

  def test_career_steps_keep_their_title(self):
    for kind in (Event.Kind.APPOINTMENT, Event.Kind.DISCHARGE):
      event = Event(kind=kind, title='Aanstelling als Beheerder', user=self.user)
      event.clean()
      self.assertEqual(event.title, 'Aanstelling als Beheerder')


class BaptismAndEducationKindTests(TestCase):
  """A baptism names itself, as a birth; education keeps its title - the
  exam or school is in it."""

  def setUp(self):
    self.user = get_user_model().objects.create(username='kinds')

  def test_baptism_names_itself(self):
    event = Event(kind=Event.Kind.BAPTISM, title='Gedoopt', user=self.user)
    event.clean()
    self.assertEqual(event.title, '')
    self.assertEqual(event.label(), 'Baptism')

  def test_education_keeps_its_title(self):
    event = Event(kind=Event.Kind.EDUCATION, title='Geslaagd voor Candidaatsexamen', user=self.user)
    event.clean()
    self.assertEqual(event.title, 'Geslaagd voor Candidaatsexamen')


class EventProofTests(TestCase):
  """Proof shown: thumbnail cards on the event's page; on a timeline folded
  to icons and a count, open the thumbnails."""

  def test_page_and_timeline(self):
    from django.test import Client
    from content.models import Content
    user = get_user_model().objects.create(username='proof', is_staff=True)
    user.save()
    person = Person.objects.create(given_name='Pieter', user=user, status='p', visibility='c')
    event = Event.objects.create(kind=Event.Kind.DEATH, year=1918, user=user)
    event.people.add(person)
    passport = Content.objects.create(name='Paspoortaanvraag', kind='document', user=user, status='p', visibility='c')
    event.content.add(passport)
    client = Client()
    client.force_login(user)
    page = client.get(event.get_absolute_url()).content.decode().replace('"', '')
    self.assertRegex(page, r'class=dashboard__thumb[^>]*href=' + passport.get_absolute_url() + '|href=' + passport.get_absolute_url() + '[^>]*class=dashboard__thumb')
    timeline = client.get(person.page_url(), follow=True).content.decode().replace('"', '')
    self.assertIn('<details class=event__content>', timeline)
    self.assertIn('1 item', timeline)


class EventExcerptTests(TestCase):
  """An event row shows its description's first paragraph, with "read more"
  to the event's page; its page shows all of it."""

  def test_first_paragraph(self):
    from events.templatetags.events import first_paragraph, has_more_paragraphs
    text = "Vertrek vanuit Nieuwdiep.\nOp 20 juni Gibraltar.\n  \nIn Suez schipbreuk."
    self.assertEqual(first_paragraph(text), "Vertrek vanuit Nieuwdiep.\nOp 20 juni Gibraltar.")
    self.assertTrue(has_more_paragraphs(text))
    self.assertFalse(has_more_paragraphs("Eén alinea.\nTwee regels."))
    self.assertEqual(first_paragraph(''), '')
    from_a_form = "Vertrek vanuit Nieuwdiep.\r\nOp 20 juni Gibraltar.\r\n\r\nIn de ochtend van 30 juni."   # a textarea's line endings
    self.assertEqual(first_paragraph(from_a_form), "Vertrek vanuit Nieuwdiep.\r\nOp 20 juni Gibraltar.")
    self.assertTrue(has_more_paragraphs(from_a_form))

  def test_on_the_timeline_and_the_page(self):
    from django.test import Client
    user = get_user_model().objects.create(username='excerpt', is_staff=True)
    user.save()
    person = Person.objects.create(given_name='Abraham', user=user, status='p', visibility='c')
    event = Event.objects.create(kind='migration', year=1873, title='Naar Indië', description='Vertrek vanuit Nieuwdiep.\n\nIn Suez schipbreuk.', user=user)
    event.people.add(person)
    client = Client()
    client.force_login(user)
    timeline = client.get(person.page_url()).content.decode()
    self.assertIn('Vertrek vanuit Nieuwdiep.', timeline)
    self.assertNotIn('In Suez schipbreuk.', timeline)
    self.assertIn('read more', timeline)
    self.assertIn('In Suez schipbreuk.', client.get(event.get_absolute_url()).content.decode())


class NarrowProofTests(TestCase):
  """"Choose a page": an event documented by a whole with parts can point
  to one of its pages instead, another later, or the whole again
  (Event.choose_content)."""

  def setUp(self):
    from django.contrib.auth.models import Permission
    from django.test import Client
    from content.models import Content
    self.editor = get_user_model().objects.create(username='narrow', is_staff=True)
    self.editor.user_permissions.add(Permission.objects.get(codename='change_event'))
    self.editor.save()
    self.event = Event.objects.create(kind='other', title='Aanstelling', year=1931, user=self.editor)
    self.almanac = Content.objects.create(name='Regeeringsalmanak', kind='book', user=self.editor, status='p', visibility='c')
    self.page = Content.objects.create(name='1931', kind='document', parent=self.almanac, position=1, user=self.editor, status='p', visibility='c')
    self.other = Content.objects.create(name='Iets anders', kind='document', user=self.editor, status='p', visibility='c')
    self.event.content.add(self.almanac)
    self.client = Client()
    self.client.force_login(self.editor)

  def narrow(self, current, chosen):
    import json
    return self.client.post(f'/api/event/{self.event.token}/choose_content/', json.dumps({'current': current.token, 'chosen': chosen.token}), content_type='application/json')

  def test_choose_a_page(self):
    self.client.post('/ui/edit/', {'on': '1', 'next': '/'})
    page = self.client.get(self.event.get_absolute_url()).content.decode()
    self.assertIn('choose a page', page)
    self.assertEqual(self.narrow(self.almanac, self.page).status_code, 200)
    self.assertEqual(list(self.event.content.all()), [self.page])
    page = self.client.get(self.event.get_absolute_url()).content.decode()
    self.assertIn('Regeeringsalmanak ›', page)                                 # whole › part
    self.assertIn('choose another page', page)                                 # and changeable again
    self.assertEqual(self.narrow(self.page, self.almanac).status_code, 200)   # back to the whole
    self.assertEqual(list(self.event.content.all()), [self.almanac])

  def test_a_freshly_linked_whole_can_choose(self):
    import json
    self.event.content.clear()
    self.client.post('/ui/edit/', {'on': '1', 'next': '/'})
    html = self.client.post(f'/api/event/{self.event.token}/link/', json.dumps({'relation': 'content', 'token': self.almanac.token}), content_type='application/json').json()['html']
    self.assertIn('choose a page', html)                                       # without a reload

  def test_only_its_own_pages(self):
    self.assertEqual(self.narrow(self.almanac, self.other).status_code, 400)
    self.assertEqual(list(self.event.content.all()), [self.almanac])


class SameDayListTests(TestCase):
  """The events page marks a row on the exact date of the one before it."""

  def test_events_page(self):
    from django.test import Client
    user = get_user_model().objects.create(username='sameday', is_staff=True)
    user.save()
    for name in ('Pieter', 'Willem'):
      twin = Person.objects.create(given_name=name, user=user, status='p', visibility='c')
      Event.objects.create(kind='birth', year=1875, month=1, day=13, user=user).people.add(twin)
    client = Client()
    client.force_login(user)
    page = client.get('/events/?kind=birth').content.decode()
    self.assertEqual(page.count('same day'), 1)


class LifeEventRuleTests(TestCase):
  """A person has one birth and one death, each one person's
  (life_event_problem) - on every way in - and Housekeeping lists what's
  from before the rule."""

  def setUp(self):
    from django.contrib.auth.models import Permission
    from django.test import Client
    self.editor = get_user_model().objects.create(username='life', is_staff=True)
    for perm in ('add_event', 'change_event', 'change_person', 'delete_content'):
      self.editor.user_permissions.add(Permission.objects.get(codename=perm))
    self.editor.save()
    self.pieter = Person.objects.create(given_name='Pieter', user=self.editor, status='p', visibility='c')
    self.willem = Person.objects.create(given_name='Willem', user=self.editor, status='p', visibility='c')
    self.birth = Event.objects.create(kind='birth', year=1875, month=1, day=13, user=self.editor)
    self.birth.people.add(self.pieter)
    self.client = Client()
    self.client.force_login(self.editor)

  def test_the_rule(self):
    from events.models import life_event_problem
    self.assertIn('one person', life_event_problem('birth', [self.pieter, self.willem]))
    self.assertIn('already has a birth', life_event_problem('birth', [self.pieter]))
    self.assertIsNone(life_event_problem('birth', [self.pieter], event=self.birth))   # itself doesn't count
    self.assertIsNone(life_event_problem('marriage', [self.pieter, self.willem]))
    self.birth.status = 'x'
    self.birth.save()
    self.assertIsNone(life_event_problem('birth', [self.pieter]))                     # a deleted one doesn't

  def test_linking_a_second_person(self):
    import json
    response = self.client.post(f'/api/event/{self.birth.token}/link/', json.dumps({'relation': 'people', 'token': self.willem.token}), content_type='application/json')
    self.assertEqual(response.status_code, 400)
    self.assertEqual(list(self.birth.people.all()), [self.pieter])

  def test_dialog_from_a_person_offers_no_birth_or_death(self):
    from events.forms import EventCreateForm
    from django.test import RequestFactory
    request = RequestFactory().get('/', {'person': self.willem.token})
    request.user = self.editor
    form = EventCreateForm(initial={'person': self.willem.token})
    form.request = request
    form.prepare()
    kinds = [value for value, _label in form.fields['kind'].choices]
    self.assertNotIn('birth', kinds)
    self.assertNotIn('death', kinds)
    self.assertIn('marriage', kinds)

  def test_changing_the_kind(self):
    from events.forms import EventWhatForm
    other = Event.objects.create(kind='other', title='Iets', user=self.editor)
    other.people.add(self.pieter)
    form = EventWhatForm({'kind': 'birth', 'title': ''}, instance=other)
    self.assertFalse(form.is_valid())
    self.assertIn('kind', form.errors)

  def test_housekeeping_lists_what_breaks_it(self):
    from dashboard.housekeeping import life_event_conflicts
    self.assertEqual(life_event_conflicts(), [])
    Event.objects.create(kind='birth', year=1880, user=self.editor).people.add(self.pieter)         # born twice
    shared = Event.objects.create(kind='death', year=1900, user=self.editor)
    shared.people.add(self.willem, Person.objects.create(given_name='Derde', user=self.editor, status='p', visibility='c'))
    kinds = sorted(row['kind'] for row in life_event_conflicts())
    self.assertEqual(kinds, ['shared', 'twice'])
    page = self.client.get('/dashboard/housekeeping/life-events/').content.decode()
    self.assertIn('Pieter', page)
