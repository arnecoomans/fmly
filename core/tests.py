from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import Client, TestCase, override_settings


class EditToggleHeaderTests(TestCase):
  """The Edit switch in header.html (cmnsd/edit/mode.py): shown to users
  with a change permission, pressed + body.is-edit-mode while on."""

  def login(self, username, perm=None):
    user = get_user_model().objects.create(username=username)
    if perm:
      user.user_permissions.add(Permission.objects.get(codename=perm))
    user.save()
    client = Client()
    client.force_login(user)
    return client

  def page(self, client):
    return client.get('/people/').content.decode().replace('"', '')

  def test_editor_gets_the_switch_off_by_default(self):
    html = self.page(self.login('editor', 'change_content'))
    self.assertIn('class=edit-toggle', html)
    self.assertIn('aria-pressed=false', html)
    self.assertNotIn('is-edit-mode', html)

  def test_switch_on_marks_the_page(self):
    client = self.login('editor', 'change_content')
    client.post('/ui/edit/', {'on': '1', 'next': '/people/'})
    html = self.page(client)
    self.assertIn('aria-pressed=true', html)
    self.assertIn('class=is-edit-mode', html)

  def test_member_and_visitor_get_no_switch(self):
    self.assertNotIn('edit-toggle', self.page(self.login('member')))
    self.assertNotIn('edit-toggle', self.page(Client()))


class MessageAreaTests(TestCase):
  """cmnsd/messages.html: always on the page, with the Django messages of
  that page load (e.g. after switching edit mode)."""

  def test_area_always_rendered(self):
    html = Client().get('/people/').content.decode().replace('"', '')
    self.assertIn('data-cmnsd-messages', html)

  def test_messages_shown_after_a_redirect(self):
    user = get_user_model().objects.create(username='editor')
    user.user_permissions.add(Permission.objects.get(codename='change_content'))
    user.save()
    client = Client()
    client.force_login(user)
    html = client.post('/ui/edit/', {'on': '1', 'next': '/people/'}, follow=True).content.decode().replace('"', '')
    self.assertIn('class=cmnsd-message cmnsd-message--info', html)
    self.assertIn('Edit mode is on.', html)


class ListEndpointTemplateTests(TestCase):
  """The API list endpoint renders <model>/<model>_list.html - a fragment.
  A page template under that name would come back whole inside the JSON
  (tags and comments had theirs there: now tag_overview / comment_overview)."""

  def setUp(self):
    from core.models import Tag
    self.user = get_user_model().objects.create(username='lister')
    self.user.save()
    Tag.objects.create(name='Boot', status='p', visibility='c', user=self.user)
    self.client.force_login(self.user)

  def test_tag_list_is_a_fragment(self):
    data = self.client.get('/api/tag/?q=boot').json()
    self.assertTrue(data['ok'])
    self.assertNotIn('<html', data.get('html', '').lower())
    self.assertIn('Boot', str(data.get('html') or data.get('results')))

  def test_comment_list_is_not_a_page(self):
    data = self.client.get('/api/comment/').json()
    self.assertNotIn('<html', data.get('html', '').lower())

  def test_pages_still_render(self):
    self.assertContains(self.client.get('/tags/'), 'tag-page__name')
    self.assertEqual(self.client.get('/comments/').status_code, 200)


class CommentTargetVisibilityTests(TestCase):
  """A comment is visible only where its target is too
  (Comment.filter_visibility) - also through the API's comment list and
  actions, not only on the comments page."""

  def setUp(self):
    from content.models import Content
    from core.models import Comment
    self.owner = get_user_model().objects.create(username='owner')
    self.owner.save()
    self.viewer = get_user_model().objects.create(username='viewer')
    self.viewer.save()
    hidden = Content.objects.create(name='Privé', kind='photo', user=self.owner, status='p', visibility='q')
    shown = Content.objects.create(name='Open', kind='photo', user=self.owner, status='p', visibility='c')
    self.on_hidden = Comment.objects.create(target=hidden, user=self.owner, content='Geheim', status='p', visibility='c')
    self.on_shown = Comment.objects.create(target=shown, user=self.owner, content='Open', status='p', visibility='c')
    self.client.force_login(self.viewer)

  def test_api_list_leaves_out_comments_on_hidden_items(self):
    tokens = [row['token'] for row in self.client.get('/api/comment/').json()['results']]
    self.assertEqual(tokens, [self.on_shown.token])

  def test_comments_page_and_owner(self):
    self.assertNotContains(self.client.get('/comments/'), 'Geheim')
    owner = Client()
    owner.force_login(self.owner)
    self.assertContains(owner.get('/comments/'), 'Geheim')                  # the item's owner sees both

  def test_no_action_on_a_hidden_items_comment(self):
    response = self.client.post(f'/api/comment/{self.on_hidden.token}/toggle_hidden/', '{}', content_type='application/json')
    self.assertEqual(response.status_code, 404)


class MarkdownAutolinkTests(TestCase):
  """|markdown links bare http(s) addresses (cmnsd/markdown/autolink.py) -
  still sanitized (nh3)."""

  def render(self, text):
    from cmnsd.templatetags.markdown import markdown
    return str(markdown(text))

  def test_bare_url_becomes_a_link_without_trailing_punctuation(self):
    html = self.render('Zie https://www.delpher.nl/view?query=a_b&coll=ddd.')
    self.assertIn('<a href="https://www.delpher.nl/view?query=a_b&amp;coll=ddd" target="_blank" rel="noopener noreferrer">', html)
    self.assertTrue(html.endswith('</a>.</p>'))

  def test_existing_links_and_code_stay_as_they_are(self):
    self.assertEqual(self.render('[bron](https://x.nl/a)').count('<a '), 1)
    self.assertNotIn('<a ', self.render('`https://code.nl`'))

  def test_only_http(self):
    self.assertNotIn('<a ', self.render('javascript:alert(1) en www.foo.nl'))


class MarkdownExternalLinksTests(TestCase):
  """|markdown: links to other sites open in a new tab
  (cmnsd/markdown/external_links.py), the site's own don't."""

  def render(self, text):
    from cmnsd.templatetags.markdown import markdown
    return str(markdown(text))

  def test_external_links_in_every_form(self):
    for text in ('[bron](https://www.delpher.nl/x)', 'zie https://openarchieven.nl/a', '<https://x.nl>'):
      self.assertIn('target="_blank"', self.render(text), text)

  def test_own_links_stay(self):
    self.assertNotIn('target=', self.render('[Willem](/person/abc/willem/)'))

  def test_no_other_target_gets_through(self):
    self.assertNotIn('target=', self.render('<a href="/x" target="_top">x</a>'))


class PrepareReleaseTests(TestCase):
  """manage.py prepare_release: the Loose end tag, the groups, and every
  account without a group a Visitor - twice is the same as once."""

  def test_prepare_release(self):
    from io import StringIO
    from django.contrib.auth.models import Group
    from django.core.management import call_command
    from core.tags import loose_end_tag
    User = get_user_model()
    User.objects.create(username='beheer', is_superuser=True)
    member = User.objects.create(username='lid')
    gone = User.objects.create(username='weg', is_active=False)
    for _ in range(2):
      call_command('prepare_release', stdout=StringIO())
    self.assertEqual(loose_end_tag().name, 'Loose end')
    visitors, editors = Group.objects.get(name='Visitors'), Group.objects.get(name='Editors')
    self.assertEqual(list(visitors.permissions.values_list('codename', flat=True)), ['add_comment'])
    member = User.objects.get(pk=member.pk)
    self.assertTrue(member.has_perm('core.add_comment'))
    self.assertFalse(member.has_perm('people.add_person'))
    self.assertFalse(gone.groups.exists())
    editor = User.objects.create(username='redacteur')
    editor.groups.add(editors)
    self.assertTrue(editor.has_perm('people.change_person'))
    self.assertTrue(editor.has_perm('content.add_transcript'))
    self.assertFalse(editor.has_perm('content.delete_content'))

  def test_all_editors(self):
    from io import StringIO
    from django.core.management import call_command
    User = get_user_model()
    User.objects.create(username='beheer', is_superuser=True)
    member = User.objects.create(username='lid')
    gone = User.objects.create(username='weg', is_active=False)
    call_command('prepare_release', all_editors=True, stdout=StringIO())
    self.assertEqual(sorted(member.groups.values_list('name', flat=True)), ['Editors', 'Visitors'])
    self.assertFalse(gone.groups.exists())

  def test_needs_a_superuser(self):
    from django.core.management import CommandError, call_command
    with self.assertRaises(CommandError):
      call_command('prepare_release')


class SearchTests(TestCase):
  """/search/ (core/search.py): every kind through its own list search,
  visibility first; transcripts, a book's author and a biography count,
  a hit in its text shows the words around it."""

  def setUp(self):
    from content.models import Content
    from people.models import Person
    User = get_user_model()
    self.user = User.objects.create(username='zoeker')
    self.user.save()
    self.other = User.objects.create(username='ander')
    self.client = Client()
    self.client.force_login(self.user)
    self.person = Person.objects.create(given_name='Albert', last_name='Coomans', biography='Het gezin kwam in 1946 weer bij elkaar in Medan.', user=self.user, status='p', visibility='c')
    Person.objects.create(given_name='Verborgen', last_name='Medan', user=self.other, status='p', visibility='q')
    self.letter = Content.objects.create(name='Brief', kind='document', user=self.user, status='p', visibility='c')

  def get(self, query, **params):
    return self.client.get('/search/', {'q': query, **params}).content.decode().replace('"', '')

  def test_names_and_texts(self):
    from content.models import Transcript
    Transcript.objects.create(content=self.letter, kind='original', language='nl', text='Lieve moeder, wij zijn veilig aangekomen in Medan.')
    html = self.get('medan')
    self.assertIn('Albert', html)                                  # by the biography
    self.assertIn('bij elkaar in <mark class=search-hit>Medan</mark>', html)
    self.assertIn('Brief', html)                                   # by the transcript
    self.assertIn('veilig aangekomen in', html)
    self.assertNotIn('Verborgen', html)                            # not theirs to see

  def test_many_event_hits_dont_add_queries(self):
    # Every hit is ranked by its name - its people and places: fetched for
    # all at once (EventQuerySet.for_list), not per event.
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    from events.models import Event
    def add(n):
      for _ in range(n):
        Event.objects.create(kind='other', title='Vendutie', description='Volgens A. de Vries', year=1900, user=self.user).people.add(self.person)
    def queries():
      with CaptureQueriesContext(connection) as captured:
        self.get('vendutie')
      return len(captured)
    add(3)
    few = queries()
    add(12)
    self.assertEqual(queries(), few)

  def test_several_words_across_people_and_places(self):
    # Each word in its own subquery (cmnsd filter_queryset): one may match a
    # person, the next a place - and an event with two matching people is
    # still one hit.
    from events.models import Event
    from people.models import Person
    from places.models import Place
    event = Event.objects.create(kind='migration', title='Overtocht', year=1946, user=self.user)
    sister = Person.objects.create(given_name='Anna', last_name='Coomans', user=self.user, status='p', visibility='c')
    event.people.add(self.person, sister)
    event.places.add(Place.objects.create(name='Medan', user=self.user))
    html = self.get('coomans medan 1946', kind='event')
    self.assertEqual(html.count('class=search-hit-row '), 1)
    self.assertIn('Overtocht', html)
    self.assertEqual(self.get('coomans padang', kind='event').count('class=search-hit-row '), 0)

  def test_a_hidden_part_doesnt_reveal_its_book(self):
    from content.models import Content, Transcript
    page = Content.objects.create(name='Pagina', kind='document', parent=self.letter, user=self.other, status='c', visibility='c')
    Transcript.objects.create(content=page, kind='original', language='nl', text='Geheime tekst over Padang')
    self.assertNotIn('Brief', self.get('padang'))
    page.status = 'p'
    page.save()
    self.assertIn('Brief', self.get('padang'))                     # visible now: its book is found

  def test_book_author(self):
    from content.models import Content
    from people.models import Person
    book = Content.objects.create(name='Gedenkboek', kind='book', user=self.user, status='p', visibility='c')
    book.ensure_detail()
    writer = Person.objects.create(given_name='Johan', last_name='Fabricius', user=self.user, status='p', visibility='c')
    book.book_detail.authors.add(writer)
    self.assertIn('Gedenkboek', self.get('fabricius'))                   # found through its linked author

  def test_one_kind_too_short_and_live(self):
    from content.models import Content
    for n in range(7):
      Content.objects.create(name=f'Foto Coomans {n}', kind='photo', user=self.user, status='p', visibility='c')
    html = self.get('coomans')
    self.assertIn('kind=content', html)                            # 7 hits, 5 shown: show all
    self.assertEqual(self.get('coomans').count('class=search-hit-row '), 1 + 5)          # Albert, 5 of the 7 photos
    self.assertEqual(self.get('coomans', kind='content').count('class=search-hit-row '), 7)
    self.assertIn('at least two letters', self.get('c'))
    response = self.client.get('/search/', {'q': 'albert'}, HTTP_X_REQUESTED_WITH='XMLHttpRequest')
    self.assertIn('Albert', response.json()['html'])

  def test_signed_in_only(self):
    self.assertEqual(Client().get('/search/?q=medan').status_code, 302)
    self.assertNotIn('action=/search/', Client().get('/people/').content.decode().replace('"', ''))
    self.assertIn('action=/search/', self.client.get('/people/').content.decode().replace('"', ''))


class AdminLinkAndHierarchyTests(TestCase):
  """A comment links to where it's shown (admin "view on site"); a tag's
  hierarchy can't loop, and a looped one (saved around clean) still shows."""

  def test_comment_url(self):
    from content.models import Content
    from core.models import Comment
    user = get_user_model().objects.create(username='a')
    item = Content.objects.create(name='Foto', user=user, status='p', visibility='c')
    comment = Comment.objects.create(target=item, user=user, content='Mooi', status='p')
    self.assertEqual(comment.get_absolute_url(), f'{item.get_absolute_url()}#comment-{comment.token}')

  def test_no_loops(self):
    from django.core.exceptions import ValidationError
    from core.models import Tag
    user = get_user_model().objects.create(username='a')
    root = Tag.objects.create(name='Collection', user=user)
    child = Tag.objects.create(name='Paspoort', parent=root, user=user)
    root.parent = child
    with self.assertRaises(ValidationError):
      root.clean()
    Tag.objects.filter(pk=child.pk).update(parent=child)   # as the import once did
    child.refresh_from_db()
    self.assertEqual(str(child), 'Paspoort')


class PreferencesTests(TestCase):
  """/preferences/: language and family; relatives' accounts first."""

  def test_family_and_language(self):
    from people.models import Person, PersonRelation
    User = get_user_model()
    me, sister, stranger = (User.objects.create(username=n) for n in ('ik', 'zus', 'vreemde'))
    for user in (me, sister, stranger):
      user.save()
    mine = Person.objects.create(given_name='Ik', user=me, status='p', visibility='c', related_user=me)
    hers = Person.objects.create(given_name='Zus', user=me, status='p', visibility='c', related_user=sister)
    mother = Person.objects.create(given_name='Moeder', user=me, status='p', visibility='c')
    for child in (mine, hers):
      PersonRelation.objects.create(person_from=mother, person_to=child, relation_type=PersonRelation.RelationType.PARENT)
    client = Client()
    client.force_login(me)
    html = client.get('/preferences/').content.decode()
    self.assertLess(html.index('Zus'), html.index('vreemde'))               # the sister first, in the tree
    self.assertIn('in your family tree'.capitalize(), html)
    client.post('/preferences/', {'language': 'nl', 'family': [sister.pk]})
    me.refresh_from_db()
    self.assertEqual(list(me.preferences.family.all()), [sister])
    self.assertEqual(me.preferences.language, 'nl')
    self.assertEqual(Client().get('/preferences/').status_code, 302)          # signed in only

  def test_saved_on_every_change(self):
    """Issue #461: cmnsd.js autosave posts each change - JSON back, a reload
    only when the language changed (the page then shows in it)."""
    from core.models import Preferences
    me = get_user_model().objects.create(username='ik')
    me.save()
    client = Client()
    client.force_login(me)
    html = client.get('/preferences/').content.decode().replace('"', '')
    self.assertIn('data-cmnsd-autosave=quiet', html)
    self.assertIn('data-autosave-fallback', html)                              # the Save button, without JS
    ajax = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest', 'HTTP_ACCEPT': 'application/json'}
    current = Preferences.objects.get(user=me).language                        # made on the first visit
    other = 'nl' if current != 'nl' else 'en'
    response = client.post('/preferences/', {'language': current, 'superstitious': 'on'}, **ajax)
    self.assertEqual((response.status_code, response.json()['ok'], response.json().get('reload')), (200, True, False))
    self.assertTrue(Preferences.objects.get(user=me).superstitious)
    response = client.post('/preferences/', {'language': other, 'superstitious': 'on'}, **ajax)
    self.assertTrue(response.json()['reload'])                                 # another language: the page reloads in it
    response = client.post('/preferences/', {'language': 'xx'}, **ajax)
    self.assertEqual(response.status_code, 400)                                # not saved, said why
    menu = client.get('/people/').content.decode().replace('"', '')
    self.assertIn('href=/accounts/profile/', menu)
    self.assertIn('href=/preferences/', menu)


class FamilyLabelTests(TestCase):
  """CMNSD_VISIBILITY_FAMILY_LABEL renames level 'f' (friends, say) - only
  the name: the value, CSS classes and access stay the same."""

  def setUp(self):
    self.user = get_user_model().objects.create(username='ik', is_staff=True, is_superuser=True)
    self.user.save()

  def person(self):
    from people.models import Person
    return Person.objects.create(given_name='Gerrit', user=self.user, status='p', visibility='f')

  def test_default_is_family(self):
    person = self.person()
    self.assertEqual(person.get_visibility_display(), 'Family')
    self.assertEqual(person.visibility_key, 'family')

  @override_settings(CMNSD_VISIBILITY_FAMILY_LABEL='Friends')
  def test_renamed(self):
    from cmnsd.models.Mention import mention_reach
    from core.forms import PreferencesForm
    from people.models import Person
    person = self.person()
    self.assertEqual(person.get_visibility_display(), 'Friends')
    self.assertIn(('f', 'Friends'), Person.Visibility.choices)
    self.assertEqual(person.visibility_key, 'family')                     # the CSS class stays
    self.assertEqual(mention_reach(person)[2], 'friends only')
    form = PreferencesForm(user=self.user)
    self.assertEqual(form.fields['family'].label, 'friends')
    client = Client()
    client.force_login(self.user)
    html = client.get(person.get_absolute_url()).content.decode()
    self.assertIn('visibility-pill--family', html)
    self.assertIn('Friends', html)

  @override_settings(CMNSD_VISIBILITY_FAMILY_LABEL='Friends')
  def test_renaming_needs_no_migration(self):
    from io import StringIO
    from django.core.management import call_command
    call_command('makemigrations', '--check', '--dry-run', stdout=StringIO())   # exits on changes


class MultilingualPageTests(TestCase):
  """cmnsd Page per language: the visitor's language, else the site's
  default; create_default_pages makes the cookie statement in both."""

  def test_language_and_fallback(self):
    from io import StringIO
    from django.core.management import call_command
    from cmnsd.models import Page
    from core.models import Preferences
    call_command('create_default_pages', stdout=StringIO())
    self.assertEqual(Page.objects.filter(slug='cookie-statement').count(), 2)
    self.assertContains(Client().get('/pages/cookie-statement/'), 'Cookie statement')    # signed out: the default
    user = get_user_model().objects.create(username='nederlander')
    user.save()
    Preferences.objects.create(user=user, language='nl')
    client = Client()
    client.force_login(user)
    self.assertContains(client.get('/pages/cookie-statement/'), 'Cookieverklaring')
    Page.objects.create(slug='over', language='en', title='About', body='Hi', status='p')
    self.assertContains(client.get('/pages/over/'), 'About')                               # no Dutch one: the default
    self.assertEqual(client.get('/pages/nergens/').status_code, 404)


def _broken_view(request):
  raise RuntimeError("broken on purpose")


# ErrorPageTests' own URLs: a view that fails, with the site's handler500.
from django.urls import path as _path   # noqa: E402
urlpatterns = [_path('broken/', _broken_view)]
handler500 = 'cmnsd.views.errors.server_error'


class ErrorPageTests(TestCase):
  """Error pages besides 400/403/404: a server error (cmnsd server_error -
  rendered without the request's context), a form open too long
  (403_csrf.html), and nginx's static page for when gunicorn doesn't answer."""

  def test_site_uses_the_server_error_page(self):
    from django.urls import get_resolver
    self.assertEqual(get_resolver().resolve_error_handler(500).__name__, 'server_error')

  def test_server_error_page(self):
    from django.test import override_settings
    with override_settings(ROOT_URLCONF='core.tests'), self.assertLogs('django.request', 'ERROR') as logged:
      response = Client(raise_request_exception=False).get('/broken/')
    self.assertIn('broken on purpose', '\n'.join(logged.output) + str(logged.records[0].exc_info))   # logged, with its traceback
    self.assertEqual(response.status_code, 500)
    self.assertContains(response, 'Something went wrong', status_code=500)
    self.assertContains(response, 'err-card', status_code=500)                  # the standalone page, not Django's bare one

  def test_server_error_needs_no_request_context(self):
    from django.test import RequestFactory
    from cmnsd.views.errors import server_error
    response = server_error(RequestFactory().get('/'))                          # no user, no session: still a page
    self.assertEqual(response.status_code, 500)

  def test_a_form_open_too_long(self):
    user = get_user_model().objects.create(username='member')
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    response = client.post('/preferences/', {'language': ''})                    # no CSRF token: as an expired form
    self.assertEqual(response.status_code, 403)
    self.assertContains(response, 'open too long', status_code=403)

  def test_static_page_for_nginx(self):
    from pathlib import Path
    from django.conf import settings
    page = (Path(settings.BASE_DIR) / 'static' / 'errorpages' / '50x.html').read_text()
    self.assertIn('http-equiv="refresh"', page)
    self.assertNotIn('{%', page)                                                  # plain HTML: nginx serves it as is


class CommentVisibilityTests(TestCase):
  """A comment is never more visible than what it's on when written (issue
  #481): it takes its item's visibility and may be narrower. A later change
  of the item changes no comment - a loose end lists what doesn't fit."""

  def setUp(self):
    import json
    from django.contrib.auth.models import Permission
    from content.models import Content
    from core.models import Comment
    self.Comment = Comment
    self.json = json
    User = get_user_model()
    self.author = User.objects.create(username='schrijver')
    self.author.user_permissions.add(Permission.objects.get(codename='add_comment'))
    self.author.save()
    self.other = User.objects.create(username='ander2')
    self.other.save()
    self.staff = User.objects.create(username='beheer2', is_staff=True)
    self.staff.user_permissions.add(Permission.objects.get(codename='change_content'))
    self.staff.save()
    self.item = Content.objects.create(name='Familiefoto', kind='photo', user=self.author, status='p', visibility='f')   # family: the author's own
    self.client = Client()
    self.client.force_login(self.author)

  def post(self, **data):
    return self.client.post(f'/api/content/{self.item.token}/add_comment/', self.json.dumps({'content': 'Dat is oom Willem', **data}), content_type='application/json')

  def last(self):
    return self.Comment.objects.order_by('-pk').first()

  def test_takes_its_items_visibility(self):
    self.assertEqual(self.post().status_code, 200)
    self.assertEqual(self.last().visibility, 'f')                              # not the site default (community)

  def test_narrower_allowed_wider_refused(self):
    self.assertEqual(self.post(visibility='q').status_code, 200)
    self.assertEqual(self.last().visibility, 'q')
    self.assertEqual(self.post(visibility='c').status_code, 400)               # wider than the item

  def test_who_may_change_it(self):
    """Its author, or staff - who must be able to see it, as anywhere."""
    from content.models import Content
    self.item.visibility = 'c'
    self.item.save()
    self.post()
    comment = self.last()
    def change(user, level):
      client = Client()
      client.force_login(user)
      return client.post(f'/api/comment/{comment.token}/set_visibility/', self.json.dumps({'visibility': level}), content_type='application/json')
    self.assertEqual(change(self.author, 'p').status_code, 400)                # never wider than the item
    self.assertEqual(change(self.other, 'f').status_code, 403)                 # not theirs
    self.assertEqual(change(self.staff, 'f').status_code, 200)
    comment.refresh_from_db()
    self.assertEqual(comment.visibility, 'f')

  def test_an_item_narrowed_leaves_its_comments(self):
    """No automatic narrowing: a mistake would hide comments for good -
    a loose end shows it instead, for staff to decide."""
    from content.models import Content
    self.item.visibility = 'c'
    self.item.save()
    self.post()
    item = Content.objects.get(pk=self.item.pk)
    item.visibility = 'f'
    item.save()
    self.assertEqual(self.last().visibility, 'c')                              # untouched
    client = Client()
    client.force_login(self.author)
    comment = self.last()
    keep = client.post(f'/api/comment/{comment.token}/set_visibility/', self.json.dumps({'visibility': 'c'}), content_type='application/json')
    self.assertEqual(keep.status_code, 200)                                    # keeping its own level isn't refused

  def test_an_event_has_no_cap(self):
    from core.models import comment_visibility_for
    from events.models import Event
    default, choices = comment_visibility_for(Event(kind='other', title='Feest'))
    self.assertEqual(default, 'c')
    self.assertEqual(len(choices), 4)

  def test_loose_end_wider_only(self):
    """Wider than its item (narrowed after it): listed for staff. Narrower:
    its author's choice, not listed."""
    from content.models import Content
    from dashboard import blocks
    from django.contrib.auth.models import Permission
    from django.test import RequestFactory
    self.item.visibility = 'c'
    self.item.save()
    self.post()
    wide = self.last()
    self.post(visibility='q')                                                  # an aside: not for review
    item = Content.objects.get(pk=self.item.pk)
    item.visibility = 'f'
    item.save()
    self.author.user_permissions.add(Permission.objects.get(codename='change_content'))   # an editor, who may see them
    request = RequestFactory().get('/')
    request.user = self.author
    self.assertEqual([c.pk for c in blocks.loose_end_items('wider-comments', request)], [wide.pk])
    page = self.client.get('/dashboard/loose-ends/wider-comments/').content.decode()
    self.assertIn('Narrow to family', page)

  def test_notice_after_narrowing(self):
    """Narrowed: a notice under the visibility choice, one click narrows
    its wider comments."""
    from content.models import Content
    from django.contrib.auth.models import Permission
    self.author.user_permissions.add(Permission.objects.get(codename='change_content'))
    self.item.visibility = 'c'
    self.item.save()
    self.post()
    self.post(visibility='q')
    item = Content.objects.get(pk=self.item.pk)
    item.visibility = 'f'
    item.save()
    self.client.post('/ui/edit/', {'on': '1', 'next': '/'})
    page = self.client.get(item.get_absolute_url()).content.decode()
    self.assertIn('1 comment is more visible than this now.', page)            # the aside isn't counted
    response = self.client.post(f'/api/content/{item.token}/narrow_comments/', '{}', content_type='application/json')
    self.assertEqual(response.status_code, 200)
    self.assertEqual(sorted(self.Comment.objects.filter(target_id=item.pk).values_list('visibility', flat=True)), ['f', 'q'])
    self.assertNotIn('more visible than this now', self.client.get(item.get_absolute_url()).content.decode())


  def test_widening_staff_all_others_their_own(self):
    """Made wider: staff widen all they may see; anyone else only their own."""
    from content.models import Content
    from django.contrib.auth.models import Permission
    self.item.visibility = 'f'
    self.item.save()
    self.post()                                                                # the author's, family
    staff_client = Client()
    staff_client.force_login(self.staff)
    item = Content.objects.get(pk=self.item.pk)
    item.visibility = 'c'
    item.save()
    staff_comment = self.Comment.objects.create(target=item, user=self.staff, content='Van beheer', status='p', visibility='f')
    self.author.user_permissions.add(Permission.objects.get(codename='change_content'))
    request = __import__('django.test', fromlist=['RequestFactory']).RequestFactory().get('/')
    request.user = self.author
    self.assertEqual([c.user_id for c in item.narrower_comments(request)], [self.author.pk])   # not the staff member's
    self.client.post(f'/api/content/{item.token}/widen_comments/', '{}', content_type='application/json')
    staff_comment.refresh_from_db()
    self.assertEqual(staff_comment.visibility, 'f')                            # not theirs to widen
    self.assertEqual(self.Comment.objects.get(user=self.author, target_id=item.pk).visibility, 'c')
    staff_comment.visibility = 'f'
    staff_comment.save()
    staff_client.post(f'/api/content/{item.token}/widen_comments/', '{}', content_type='application/json')
    staff_comment.refresh_from_db()
    self.assertEqual(staff_comment.visibility, 'c')                            # staff: all they may see


class BrowserLanguageTests(TestCase):
  """Without a choice of your own, the browser's language (LocaleMiddleware):
  signed out too; a language the site doesn't have gets English; a choice
  in your preferences wins."""

  def page(self, client, path, language):
    return client.get(path, HTTP_ACCEPT_LANGUAGE=language).content.decode()

  def test_signed_out_follows_the_browser(self):
    client = Client()
    dutch = self.page(client, '/accounts/login/', 'nl-NL,nl;q=0.9')
    self.assertIn('wachtwoord vergeten?', dutch.lower())
    self.assertIn('<html lang=nl>', dutch.replace('"', ''))                      # said so, for screen readers and browsers
    english = self.page(client, '/accounts/login/', 'es-AR,es;q=0.9')           # not on the site: English
    self.assertIn('forgot password?', english.lower())
    self.assertIn('<html lang=en', english.replace('"', ''))

  def test_a_choice_wins(self):
    from core.models import Preferences
    user = get_user_model().objects.create(username='taalkeuze')
    user.save()
    client = Client()
    client.force_login(user)
    self.assertIn('Voorkeuren', self.page(client, '/preferences/', 'nl'))      # no choice: the browser's
    preferences, _created = Preferences.objects.get_or_create(user=user)
    preferences.language = 'en'
    preferences.save()
    self.assertNotIn('Voorkeuren', self.page(client, '/preferences/', 'nl'))   # chosen: English, whatever the browser


class LoginRedirectTests(TestCase):
  """Signed in without a page to return to: the dashboard, not the profile."""

  def test_password_sign_in_lands_on_the_dashboard(self):
    get_user_model().objects.create_user('relative', password='a-long-passphrase')
    response = Client().post('/accounts/login/', {'username': 'relative', 'password': 'a-long-passphrase'})
    self.assertRedirects(response, '/', fetch_redirect_response=False)

  def test_a_page_to_return_to_still_wins(self):
    get_user_model().objects.create_user('relative', password='a-long-passphrase')
    response = Client().post('/accounts/login/?next=/people/', {'username': 'relative', 'password': 'a-long-passphrase'})
    self.assertRedirects(response, '/people/', fetch_redirect_response=False)


class AccountPersonAdminTests(TestCase):
  """The account's person, set on its admin page (core.admin.AccountChangeForm):
  the link lives on the person; only people without an account yet."""

  def setUp(self):
    from people.models import Person
    User = get_user_model()
    self.root = User.objects.create(username='root', is_staff=True, is_superuser=True)
    self.root.save()
    self.account = User.objects.create(username='nicht')
    self.cousin = Person.objects.create(given_name='Marinda', last_name='van Dorp', user=self.root, status='p', visibility='c')
    self.other = Person.objects.create(given_name='Wendy', last_name='Coomans', user=self.root, status='p', visibility='c')
    self.taken = Person.objects.create(given_name='Herko', last_name='Coomans', user=self.root, status='p', visibility='c', related_user=self.root)
    self.client = Client()
    self.client.force_login(self.root)

  def save(self, person):
    response = self.client.post(f'/admin/auth/user/{self.account.pk}/change/', {
      'username': 'nicht', 'is_active': 'on', 'date_joined_0': '2026-01-01', 'date_joined_1': '00:00:00',
      'person': person.pk if person else '', '_save': 'Save',
      # The login links listed under the account (cmnsd LoginLinkInline): none.
      'login_links-TOTAL_FORMS': '0', 'login_links-INITIAL_FORMS': '0',
    })
    return response

  def person_of(self, user):
    from people.models import Person
    return Person.objects.filter(related_user=user).first()

  def test_set_change_and_clear(self):
    page = self.client.get(f'/admin/auth/user/{self.account.pk}/change/').content.decode()
    self.assertIn('Marinda', page)
    self.assertNotIn('Herko', page)                                    # has an account already
    self.assertEqual(self.save(self.cousin).status_code, 302)
    self.assertEqual(self.person_of(self.account), self.cousin)
    self.save(self.other)                                              # another person: the first one is let go
    self.assertEqual(self.person_of(self.account), self.other)
    self.cousin.refresh_from_db()
    self.assertIsNone(self.cousin.related_user)
    self.save(None)
    self.assertIsNone(self.person_of(self.account))

  def test_not_someone_elses(self):
    response = self.save(self.taken)
    self.assertEqual(response.status_code, 200)                       # refused: not among the choices
    self.taken.refresh_from_db()
    self.assertEqual(self.taken.related_user, self.root)

  def test_with_a_year_of_birth(self):
    from events.models import Event
    birth = Event.objects.create(kind=Event.Kind.BIRTH, year=1980, user=self.root)
    birth.people.add(self.cousin)
    self.assertIn('Marinda van Dorp (1980)', self.client.get(f'/admin/auth/user/{self.account.pk}/change/').content.decode())

  def test_the_likely_person_first(self):
    """By the account's name and address - suggested, not chosen."""
    from people.models import Person
    self.account.first_name, self.account.last_name = 'Marinda', 'Dorp'      # "Dorp" is "van Dorp"
    self.account.save()
    Person.objects.create(given_name='Wendy', last_name='van Dorp', user=self.root, status='p', visibility='c')
    page = self.client.get(f'/admin/auth/user/{self.account.pk}/change/').content.decode().replace('"', '')
    suggested = page[page.index('label=Suggested'):page.index('label=Family')]
    self.assertIn('Marinda van Dorp', suggested)
    self.assertNotIn('Wendy', suggested)                                # the same last name isn't enough
    self.assertNotIn('selected', suggested)                             # never chosen for you

  def test_an_address_alone(self):
    from people.names import likely_people
    from people.models import Person
    self.account.email = 'marindavandorp@example.org'
    self.assertEqual(likely_people(self.account, Person.objects.all()), [self.cousin])
    self.account.email = 'anneliesdamen@example.org'                    # a piece of a name only
    self.assertEqual(likely_people(self.account, Person.objects.all()), [])

  def test_not_someone_who_died(self):
    from events.models import Event
    death = Event.objects.create(kind=Event.Kind.DEATH, user=self.root)   # died, details unknown
    death.people.add(self.other)
    self.assertNotIn('Wendy', self.client.get(f'/admin/auth/user/{self.account.pk}/change/').content.decode())
    self.save(self.cousin)
    death.people.add(self.cousin)                                       # died since: still shown as theirs
    self.assertIn('Marinda', self.client.get(f'/admin/auth/user/{self.account.pk}/change/').content.decode())

  def test_grouped_by_how_they_belong(self):
    Person = type(self.cousin)
    Person.objects.filter(pk=self.other.pk).update(family_connection=Person.FamilyConnection.OUTSIDER)
    page = self.client.get(f'/admin/auth/user/{self.account.pk}/change/').content.decode().replace('"', '')
    family, outsiders = page.index('label=Family'), page.index('label=Outsiders')
    self.assertTrue(family < page.index('Marinda') < outsiders < page.index('Wendy'))
    self.assertNotIn('label=Possibly family', page)                    # an empty group isn't shown


class GroupTotalTests(TestCase):
  """/tags/: a group's heading counts what it and every tag below it hold,
  each item once - an item in two newspapers is one under "Krant"."""

  def test_total_over_the_tags_below(self):
    from django.contrib.auth import get_user_model
    from django.test import RequestFactory
    from content.models import Content
    from core.models import Tag
    from core.tags import tag_overview
    user = get_user_model().objects.create(username='eigenaar')
    krant = Tag.objects.create(name='Krant', user=user, status='p', visibility='c')
    trouw = Tag.objects.create(name='Trouw', parent=krant, user=user, status='p', visibility='c')
    nrc = Tag.objects.create(name='NRC', parent=krant, user=user, status='p', visibility='c')
    bijlage = Tag.objects.create(name='Bijlage', parent=nrc, user=user, status='p', visibility='c')   # a level deeper
    make = lambda name: Content.objects.create(name=name, kind='document', user=user, status='p', visibility='c')
    make('Eerste').tags.add(trouw)
    make('Tweede').tags.add(trouw, nrc)    # in two: once
    make('Derde').tags.add(bijlage)
    request = RequestFactory().get('/tags/')
    request.user = user
    groups, loose = tag_overview(request)
    group = next(tag for tag in groups if tag.pk == krant.pk)
    self.assertEqual((group.content_count, group.count), (3, 3))
    self.assertEqual({t.name: t.count for t in group.listed_children}, {'NRC': 1, 'Trouw': 2})   # its children: their own
