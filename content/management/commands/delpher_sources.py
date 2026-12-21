import time

from django.core.management.base import BaseCommand, CommandError

from content.delpher import fetch_title, is_newspaper_url, normalised, paper_name, paper_tag
from content.models import Content
from core.models import Tag


class Command(BaseCommand):
  # delpher_sources_check: the same, on the items that have a paper's tag.
  tagged_only = False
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
    "nothing to do (.post_update.sh)."
  )

  def add_arguments(self, parser):
    parser.add_argument('--dry-run', action='store_true', help="Report what would change, change nothing.")
    parser.add_argument('--parent', default='Krant', help="The top-level tag the newspapers go under (default: Krant).")
    parser.add_argument('--delay', type=float, default=1.0, help="Seconds between two Delpher pages (default: 1).")
    parser.add_argument('--limit', type=int, default=15, help="At most N Delpher pages a run (default: 15; 0: no limit).")
    parser.add_argument('--token', action='append', default=[], help="Only this item (its token) - tagged or not; repeat for more.")
    parser.add_argument('--start', type=int, default=0, help="Skip the first N items - the next batch (the summary says where).")
    parser.add_argument('--pending', action='store_true', help="Only say how many items there are to do, if any - fetches nothing.")

  def handle(self, *args, **options):
    dry_run = options['dry_run']
    parent = Tag.objects.filter(parent__isnull=True, name__iexact=options['parent']).first()
    if parent is None:
      raise CommandError(f"No top-level tag '{options['parent']}'.")
    tokens = options['token']
    if tokens:
      # Named items: tagged or not, and said when one can't be done.
      found = {item.token: item for item in Content.objects.filter(token__in=tokens).prefetch_related('tags')}
      items = []
      for token in dict.fromkeys(tokens):
        item = found.get(token)
        if item is None:
          self.stdout.write(self.style.ERROR(f"{token}: no such item"))
        elif not is_newspaper_url(item.source):
          self.stdout.write(self.style.WARNING(f"{token}: not a Delpher newspaper source"))
        else:
          items.append(item)
    else:
      items = Content.objects.filter(source__icontains='delpher.nl')
      with_paper = Content.objects.filter(tags__parent=parent).values('pk')
      items = items.filter(pk__in=with_paper) if self.tagged_only else items.exclude(pk__in=with_paper)
      items = [item for item in items.prefetch_related('tags').order_by('pk') if is_newspaper_url(item.source)]
    if options['pending']:
      # A hint after an update: nothing fetched, nothing said when none.
      if items:
        self.stdout.write(self.style.WARNING(
          f"{len(items)} Delpher newspaper item(s) {'to check' if self.tagged_only else 'without a newspaper tag'}"
          f" - run: python manage.py {'delpher_sources_check' if self.tagged_only else 'delpher_sources'}"
        ))
      return
    start = options['start']
    if start and start >= len(items):
      self.stdout.write(self.style.WARNING(f"--start {start}: there are only {len(items)} item(s) - nothing left."))
    items = items[start:]
    limit = options['limit'] or len(items)   # 0: all
    left = max(len(items) - limit, 0)
    items = items[:limit]
    tags = {}   # normalised name -> tag, so a dry run "creates" each once
    counts = dict(tagged=0, had=0, other=0, unknown=0, failed=0)
    for i, item in enumerate(items):
      if i:
        time.sleep(options['delay'])
      try:
        name = paper_name(fetch_title(item.source))
      except Exception as error:
        counts['failed'] += 1
        self.stdout.write(self.style.ERROR(f"#{item.pk}: page not fetched ({error})"))
        continue
      if not name:
        counts['unknown'] += 1
        self.stdout.write(self.style.WARNING(f"#{item.pk}: no newspaper in the page title"))
        continue
      key = normalised(name)
      if key not in tags:
        tag, action, before = paper_tag(parent, name, dry_run=dry_run)
        tags[key] = tag
        if action == 'renamed':
          self.stdout.write(f"tag '{before}' renamed to '{name}'")
        elif action == 'created':
          self.stdout.write(f"tag '{name}' created")
      tag = tags[key]
      papers = [t for t in item.tags.all() if t.parent_id == parent.pk]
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
    prefix = "Dry run - nothing changed. " if dry_run else ""
    self.stdout.write(self.style.SUCCESS(
      f"{prefix}{len(items)} newspaper item(s): {counts['tagged']} tagged, {counts['had']} had the tag, "
      f"{counts['other']} with another paper's tag, {counts['unknown']} not recognised, {counts['failed']} not fetched."
      # Tagging shrinks the list, so a next run starts at the top - unless
      # nothing was tagged: a dry run, or the check.
      + (f" {left} left for a next run" + (f" (--start {start + len(items)})." if self.tagged_only or dry_run else ".") if left else "")
    ))
