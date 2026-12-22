from content.delpher import paper_date
from content.models import Content

from ._delpher import DelpherCommand


class Command(DelpherCommand):
  pending_text = 'without a date'
  command_name = 'delpher_dates'
  help = (
    "Date every item with a Delpher newspaper source that has no year yet "
    "- the day the paper came out, from the title of the Delpher page "
    "('Trouw » 24 nov 1994 - Art. 173 | Delpher', content/delpher.py), one "
    "page a second. An item with a year is left alone; with --token one "
    "whose date differs is reported, not changed. At most 15 pages a run "
    "(--limit N, --limit 0 for all), --start N skips the first N, "
    "--dry-run changes nothing, --pending only counts (.post_update.sh). "
    "The paper's tag: delpher_sources."
  )

  def candidates(self):
    return Content.objects.filter(year__isnull=True)

  def counts(self):
    return dict(dated=0, had=0, other=0, unknown=0, failed=0)

  def process(self, item, title, counts, dry_run):
    day = paper_date(title)
    if day is None:
      counts['unknown'] += 1
      self.stdout.write(self.style.WARNING(f"#{item.pk}: no date in the page title"))
      return
    if item.year is not None:
      # Only through --token: its own date stays.
      if (item.year, item.month, item.day) == (day.year, day.month, day.day):
        counts['had'] += 1
      else:
        counts['other'] += 1
        own = '-'.join(str(part) for part in (item.year, item.month, item.day) if part)
        self.stdout.write(self.style.WARNING(f"#{item.pk}: dated {own}, Delpher says {day.isoformat()} - not changed"))
      return
    counts['dated'] += 1
    if not dry_run:
      item.year, item.month, item.day = day.year, day.month, day.day
      item.date_qualifier = Content.DateQualifier.EXACT
      item.save()

  def summary(self, counts):
    return (
      f"{counts['dated']} dated, {counts['had']} had that date, {counts['other']} with another date, "
      f"{counts['unknown']} not recognised, {counts['failed']} not fetched"
    )
