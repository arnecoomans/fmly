from io import StringIO
from unittest import mock

from django.core.management import call_command

from datetime import date

from content.delpher import is_newspaper_url, normalised, paper_date, paper_name
from content.models import Content
from core.models import Tag

from .test_models import ContentTestCase

ARTICLE = 'https://www.delpher.nl/nl/kranten/view?coll=ddd&identifier=MMKB00:000000001:mpeg21:a0001'


class PaperNameTests(ContentTestCase):
  def test_from_the_page_title(self):
    self.assertEqual(paper_name('Trouw » 24 nov 1994 - Art. 173 | Delpher'), 'Trouw')
    self.assertEqual(
      paper_name('De locomotief : Samarangsch handels- en advertentie-blad » 10 sep 1891 - Art. 55 | Delpher'),
      'De locomotief',
    )
    self.assertEqual(paper_name('De Tĳd : godsdienstig-staatkundig dagblad » 03 jun 1930 - Art. 124 | Delpher'), 'De Tĳd')
    self.assertIsNone(paper_name('Niet gevonden | Delpher'))
    self.assertIsNone(paper_name(None))

  def test_the_date(self):
    self.assertEqual(paper_date('Trouw » 24 nov 1994 - Art. 173 | Delpher'), date(1994, 11, 24))
    self.assertEqual(paper_date('De Tĳd : godsdienstig-staatkundig dagblad » 03 maa 1930 - Art. 124 | Delpher'), date(1930, 3, 3))
    self.assertEqual(paper_date('Het nieuws van den dag » 10 mei 1921 - Art. 2 | Delpher'), date(1921, 5, 10))
    self.assertIsNone(paper_date('Trouw » 31 feb 1994 - Art. 1 | Delpher'))   # no such day
    self.assertIsNone(paper_date('Niet gevonden | Delpher'))
    self.assertIsNone(paper_date(None))

  def test_only_newspapers(self):
    self.assertTrue(is_newspaper_url(ARTICLE))
    self.assertFalse(is_newspaper_url('https://www.delpher.nl/nl/tijdschriften/view?identifier=MMKB00:000000001:00001'))
    self.assertFalse(is_newspaper_url('https://example.org/kranten/view'))

  def test_normalised(self):
    self.assertEqual(normalised('De Tĳd-  godsdienstig'), normalised('de tijd godsdienstig'))
    self.assertEqual(normalised('De Locomotief'), normalised('De locomotief'))


class DelpherSourcesTests(ContentTestCase):
  """manage.py delpher_sources: items with a Delpher newspaper source get a
  tag under Krant with the paper's short name."""

  def setUp(self):
    super().setUp()
    self.user.save()
    self.krant = Tag.objects.create(name='Krant', user=self.user, visibility='c', status='p')

  def item(self, name, source=ARTICLE):
    return self.make(name=name, kind=Content.Kind.DOCUMENT, status='p', visibility='c', source=source)

  def paper(self, name):
    return Tag.objects.create(name=name, parent=self.krant, user=self.user, visibility='c', status='p')

  def run_command(self, titles, *args):
    """titles: page title per call, in item order. '--check' in args: the
    delpher_sources_check command."""
    command = 'delpher_sources_check' if '--check' in args else 'delpher_sources'
    out = StringIO()
    with mock.patch('content.management.commands._delpher.fetch_title', side_effect=titles):
      call_command(command, '--delay=0', *[arg for arg in args if arg != '--check'], stdout=out)
    return out.getvalue()

  def papers(self, item):
    return [t.name for t in item.tags.filter(parent=self.krant)]

  def test_tags_with_a_new_short_name(self):
    item = self.item('Bericht')
    self.run_command(['De locomotief : Samarangsch handels- en advertentie-blad » 10 sep 1891 - Art. 55 | Delpher'])
    self.assertEqual(self.papers(item), ['De locomotief'])
    tag = Tag.objects.get(parent=self.krant, name='De locomotief')
    self.assertEqual((tag.user, tag.visibility, tag.status), (self.user, 'c', 'p'))

  def test_finds_an_existing_tag_whatever_its_case(self):
    existing = self.paper('De Locomotief')
    item = self.item('Bericht')
    self.run_command(['De locomotief » 22 maa 1907 - Art. 76 | Delpher'])
    self.assertEqual(self.papers(item), ['De Locomotief'])
    self.assertEqual(self.krant.children.count(), 1)
    existing.refresh_from_db()
    self.assertEqual(existing.name, 'De Locomotief')

  def test_renames_a_long_name(self):
    long = self.paper('Het Vaderland - staat- en letterkundig nieuwsblad')
    tagged = self.item('Al getagd')
    tagged.tags.add(long)
    out = self.run_command(['Het Vaderland : staat- en letterkundig nieuwsblad » 23 apr 1929 - Art. 218 | Delpher'], '--check')
    long.refresh_from_db()
    self.assertEqual(long.name, 'Het Vaderland')
    self.assertEqual(self.papers(tagged), ['Het Vaderland'])
    self.assertIn('renamed', out)

  def test_another_paper_is_reported_not_changed(self):
    item = self.item('Bericht')
    item.tags.add(self.paper('Algemeen Handelsblad'))
    self.assertIn('0 newspaper item(s)', self.run_command([]))   # tagged: skipped, delpher_sources_check reads it
    out = self.run_command(['Haagsche courant » 15 dec 1928 - Art. 158 | Delpher'], '--check')
    self.assertEqual(self.papers(item), ['Algemeen Handelsblad'])
    self.assertIn("Delpher says 'Haagsche courant'", out)

  def test_dry_run_changes_nothing(self):
    long = self.paper('Het Vaderland - staat- en letterkundig nieuwsblad')
    item = self.item('Bericht')
    self.item('Tweede')
    out = self.run_command(['Trouw » 24 nov 1994 - Art. 1 | Delpher', 'Het Vaderland » 1 jan 1929 - Art. 1 | Delpher'], '--dry-run')
    self.assertEqual(self.papers(item), [])
    self.assertFalse(Tag.objects.filter(name='Trouw').exists())
    long.refresh_from_db()
    self.assertNotEqual(long.name, 'Het Vaderland')
    self.assertIn("tag 'Trouw' created", out)
    self.assertIn('Dry run', out)

  def test_skips_other_sources_and_unknown_pages(self):
    self.item('Tijdschrift', source='https://www.delpher.nl/nl/tijdschriften/view?identifier=MMKB00:000000001:00001')
    self.item('Elders', source='https://example.org/page')
    item = self.item('Weg')
    out = self.run_command(['Niet gevonden | Delpher'])   # one call: only the newspaper item
    self.assertEqual(self.papers(item), [])
    self.assertIn('1 newspaper item(s)', out)
    self.assertIn('1 not recognised', out)

  def test_at_most_a_limit_per_run(self):
    items = [self.item(f'Bericht {n}') for n in range(3)]
    out = self.run_command(['Trouw » 1 jan 1990 - Art. 1 | Delpher'] * 2, '--limit=2')
    self.assertIn('1 left for a next run', out)
    self.assertEqual([bool(self.papers(item)) for item in items], [True, True, False])
    self.run_command(['Trouw » 1 jan 1990 - Art. 1 | Delpher'], '--limit=2')   # the next run: the one left
    self.assertEqual(self.papers(items[2]), ['Trouw'])

  def test_limit_zero_is_all(self):
    items = [self.item(f'Bericht {n}') for n in range(3)]
    out = self.run_command(['Trouw » 1 jan 1990 - Art. 1 | Delpher'] * 3, '--limit=0')
    self.assertNotIn('left for a next run', out)
    self.assertTrue(all(self.papers(item) for item in items))

  def test_check_in_batches(self):
    trouw = self.paper('Trouw')
    for n in range(3):
      self.item(f'Bericht {n}').tags.add(trouw)
    out = self.run_command(['Trouw » 1 jan 1990 - Art. 1 | Delpher'] * 2, '--check', '--limit=2')
    self.assertIn('1 left for a next run (--start 2)', out)
    out = self.run_command(['Trouw » 1 jan 1990 - Art. 1 | Delpher'], '--check', '--limit=2', '--start=2')
    self.assertIn('1 newspaper item(s)', out)
    self.assertNotIn('left for a next run', out)
    out = self.run_command([], '--check', '--start=5')
    self.assertIn('--start 5: there are only 3 item(s)', out)

  def test_only_the_given_tokens(self):
    first, second, other = self.item('Eerste'), self.item('Tweede'), self.item('Ander')
    second.tags.add(self.paper('Trouw'))   # tagged: done anyway
    out = self.run_command(
      ['Trouw » 1 jan 1990 - Art. 1 | Delpher'] * 2,
      f'--token={first.token}', f'--token={second.token}', '--token=nosuchtoken',
    )
    self.assertEqual(self.papers(first), ['Trouw'])
    self.assertEqual(self.papers(other), [])
    self.assertIn('2 newspaper item(s): 1 tagged, 1 had the tag', out)
    self.assertIn('nosuchtoken: no such item', out)

  def test_pending_counts_without_fetching(self):
    self.item('Eerste'), self.item('Tweede')
    self.item('Gedaan').tags.add(self.paper('Trouw'))
    out = self.run_command([], '--pending')                                       # no titles: a fetch would fail
    self.assertEqual(out.strip(), '2 Delpher newspaper item(s) without a newspaper tag - run: python manage.py delpher_sources')
    self.assertIn('1 Delpher newspaper item(s) to check', self.run_command([], '--check', '--pending'))

  def test_pending_is_silent_with_nothing_to_do(self):
    self.item('Gedaan').tags.add(self.paper('Trouw'))
    self.assertEqual(self.run_command([], '--pending'), '')


class DelpherDatesTests(ContentTestCase):
  """manage.py delpher_dates: items with a Delpher newspaper source and no
  year get the paper's date from the page title."""
  TITLE = 'Trouw » 24 nov 1994 - Art. 173 | Delpher'

  def setUp(self):
    super().setUp()
    self.user.save()

  def item(self, name, source=ARTICLE, **fields):
    return self.make(name=name, kind=Content.Kind.DOCUMENT, status='p', visibility='c', source=source, **fields)

  def run_command(self, titles, *args):
    out = StringIO()
    with mock.patch('content.management.commands._delpher.fetch_title', side_effect=titles):
      call_command('delpher_dates', '--delay=0', *args, stdout=out)
    return out.getvalue()

  def test_dates_the_undated_only(self):
    undated = self.item('Bericht')
    dated = self.item('Gedateerd', year=1990)
    self.item('Elders', source='https://example.org/artikel')
    out = self.run_command([self.TITLE])
    undated.refresh_from_db()
    self.assertEqual((undated.year, undated.month, undated.day), (1994, 11, 24))
    self.assertEqual(Content.objects.get(pk=dated.pk).year, 1990)
    self.assertIn('1 newspaper item(s): 1 dated', out)

  def test_dry_run_and_unrecognised(self):
    item = self.item('Bericht')
    self.assertIn('Dry run', self.run_command([self.TITLE], '--dry-run'))
    self.assertIsNone(Content.objects.get(pk=item.pk).year)
    self.assertIn('no date in the page title', self.run_command(['Niet gevonden | Delpher']))

  def test_a_token_with_another_date_is_reported(self):
    item = self.item('Bericht', year=1994, month=11, day=23)
    out = self.run_command([self.TITLE], f'--token={item.token}')
    self.assertIn('dated 1994-11-23, Delpher says 1994-11-24 - not changed', out)
    self.assertEqual(Content.objects.get(pk=item.pk).day, 23)

  def test_pending(self):
    self.item('Bericht'), self.item('Gedateerd', year=1990)
    self.assertEqual(self.run_command([], '--pending').strip(), '1 Delpher newspaper item(s) without a date - run: python manage.py delpher_dates')
    Content.objects.update(year=1990)
    self.assertEqual(self.run_command([], '--pending'), '')
