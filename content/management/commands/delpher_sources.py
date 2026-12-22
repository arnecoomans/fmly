from django.core.management.base import CommandError

from content.delpher import normalised, paper_name, paper_tag
from content.models import Content
from core.models import Tag

from ._delpher import DelpherCommand


class Command(DelpherCommand):
  # delpher_sources_check: the same, on the items that have a paper's tag.
  tagged_only = False
  pending_text = 'without a newspaper tag'
  command_name = 'delpher_sources'
  help = (
    "Tag every item with a Delpher newspaper source with its newspaper - a "
    "tag under 'Krant' (--parent), by its short name: 'De locomotief', "
    "not 'De locomotief : Samarangsch handels- en advertentie-blad'. Reads "
    "the name from the title of the Delpher page (content/delpher.py), one "
    "page a second. An existing tag is found whatever its case; one with "
    "the long name is renamed to the short one. At most 15 pages a run "
    "(--limit N, --limit 0 for all), not to load Delpher: run it again for "
    "the next ones. Items with a paper's tag already are skipped - "
    "delpher_sources_check reads those. --token <token> (repeatable) does "
    "only those items, tagged or not. --start N skips the first N (a dry "
    "run in batches - the summary gives N). Idempotent. --dry-run changes "
    "nothing. --pending only counts, fetches nothing: silent when there is "
    "nothing to do (.post_update.sh). Dates: delpher_dates."
  )

  def add_arguments(self, parser):
    super().add_arguments(parser)
    parser.add_argument('--parent', default='Krant', help="The top-level tag the newspapers go under (default: Krant).")

  def prepare(self, options):
    self.parent = Tag.objects.filter(parent__isnull=True, name__iexact=options['parent']).first()
    if self.parent is None:
      raise CommandError(f"No top-level tag '{options['parent']}'.")
    self.changes_items = not self.tagged_only
    self.tags = {}   # normalised name -> tag, so a dry run "creates" each once

  def candidates(self):
    with_paper = Content.objects.filter(tags__parent=self.parent).values('pk')
    items = Content.objects.all()
    return items.filter(pk__in=with_paper) if self.tagged_only else items.exclude(pk__in=with_paper)

  def counts(self):
    return dict(tagged=0, had=0, other=0, unknown=0, failed=0)

  def process(self, item, title, counts, dry_run):
    name = paper_name(title)
    if not name:
      counts['unknown'] += 1
      self.stdout.write(self.style.WARNING(f"#{item.pk}: no newspaper in the page title"))
      return
    key = normalised(name)
    if key not in self.tags:
      tag, action, before = paper_tag(self.parent, name, dry_run=dry_run)
      self.tags[key] = tag
      if action == 'renamed':
        self.stdout.write(f"tag '{before}' renamed to '{name}'")
      elif action == 'created':
        self.stdout.write(f"tag '{name}' created")
    tag = self.tags[key]
    papers = [t for t in item.tags.all() if t.parent_id == self.parent.pk]
    if tag.pk and any(t.pk == tag.pk for t in papers):
      counts['had'] += 1
    elif papers:
      counts['other'] += 1
      self.stdout.write(self.style.WARNING(
        f"#{item.pk}: tagged {', '.join(repr(t.name) for t in papers)}, Delpher says '{name}' - not changed"
      ))
    else:
      counts['tagged'] += 1
      if not dry_run:
        item.tags.add(tag)

  def summary(self, counts):
    return (
      f"{counts['tagged']} tagged, {counts['had']} had the tag, {counts['other']} with another paper's tag, "
      f"{counts['unknown']} not recognised, {counts['failed']} not fetched"
    )
