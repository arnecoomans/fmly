import time

from django.core.management.base import BaseCommand

from content.delpher import fetch_title, is_newspaper_url
from content.models import Content


class DelpherCommand(BaseCommand):
  """What delpher_sources, delpher_sources_check and delpher_dates share:
  the items with a Delpher newspaper source still to do (candidates()), or
  those of --token; each one's page title fetched, a second apart (--delay),
  at most 15 a run (--limit; 0: all), --start N to skip the first N;
  --dry-run changes nothing; --pending only counts - silent with nothing to
  do (.post_update.sh). A subclass says what to do with a title (process)."""
  # Doing an item takes it off the list, so a next run starts at the top -
  # unless the run changes nothing (a dry run, a check).
  changes_items = True
  # Under --pending: "<n> Delpher newspaper item(s) <pending_text> - run: …"
  pending_text = ''
  command_name = ''

  def add_arguments(self, parser):
    parser.add_argument('--dry-run', action='store_true', help="Report what would change, change nothing.")
    parser.add_argument('--delay', type=float, default=1.0, help="Seconds between two Delpher pages (default: 1).")
    parser.add_argument('--limit', type=int, default=15, help="At most N Delpher pages a run (default: 15; 0: no limit).")
    parser.add_argument('--token', action='append', default=[], help="Only this item (its token) - done or not; repeat for more.")
    parser.add_argument('--start', type=int, default=0, help="Skip the first N items - the next batch (the summary says where).")
    parser.add_argument('--pending', action='store_true', help="Only say how many items there are to do, if any - fetches nothing.")

  # --- for a subclass ---------------------------------------------------------

  def prepare(self, options):
    """Before anything: check the options, set up what process() needs."""

  def candidates(self):
    """The items still to do (a queryset - newspaper links are picked
    from it)."""
    raise NotImplementedError

  def counts(self):
    raise NotImplementedError

  def process(self, item, title, counts, dry_run):
    """Do this item with its page's title; count it in `counts`."""
    raise NotImplementedError

  def summary(self, counts):
    raise NotImplementedError

  # --- the run ----------------------------------------------------------------

  def handle(self, *args, **options):
    self.prepare(options)
    dry_run = options['dry_run']
    tokens = options['token']
    if tokens and not options['pending']:
      # Named items: done or not, and said when one can't be done.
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
      items = self.candidates().filter(source__icontains='delpher.nl')
      items = [item for item in items.prefetch_related('tags').order_by('pk') if is_newspaper_url(item.source)]
    if options['pending']:
      # A hint after an update: nothing fetched, nothing said when none.
      if items:
        self.stdout.write(self.style.WARNING(
          f"{len(items)} Delpher newspaper item(s) {self.pending_text} - run: python manage.py {self.command_name}"
        ))
      return
    start = options['start']
    if start and start >= len(items):
      self.stdout.write(self.style.WARNING(f"--start {start}: there are only {len(items)} item(s) - nothing left."))
    items = items[start:]
    limit = options['limit'] or len(items)   # 0: all
    left = max(len(items) - limit, 0)
    items = items[:limit]
    counts = self.counts()
    for i, item in enumerate(items):
      if i:
        time.sleep(options['delay'])
      try:
        title = fetch_title(item.source)
      except Exception as error:
        counts['failed'] += 1
        self.stdout.write(self.style.ERROR(f"#{item.pk}: page not fetched ({error})"))
        continue
      self.process(item, title, counts, dry_run)
    prefix = "Dry run - nothing changed. " if dry_run else ""
    self.stdout.write(self.style.SUCCESS(
      f"{prefix}{len(items)} newspaper item(s): {self.summary(counts)}."
      + (f" {left} left for a next run" + (f" (--start {start + len(items)})." if not self.changes_items or dry_run else ".") if left else "")
    ))
