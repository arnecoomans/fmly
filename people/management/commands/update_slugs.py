from django.core.management.base import BaseCommand

from people.models import Person


class Command(BaseCommand):
  help = (
    "Bring every person's slug up to the standard - name and years "
    "(Person.get_slug_source). Run after this release, after an import or "
    "loaddata, after a new standard, or now and then as a safety net. "
    "Only writes the slugs: no modified dates."
  )

  def add_arguments(self, parser):
    parser.add_argument('--dry-run', action='store_true', help="List old -> new, save nothing.")

  def handle(self, *args, dry_run=False, **options):
    # Every person, deleted ones too: slugs are unique across all of them.
    # Lifespans in one query, not two per person.
    people = Person._attach_lifespan(Person.objects.order_by('pk'))
    changed = 0
    for person in people:
      old = person.slug
      if dry_run:
        base = person._slug_base()
        if person._slug_matches_source(base):
          continue
        # Against today's slugs - a few may get another -N for real.
        new = person._generate_unique_slug(base)
      else:
        if not person.refresh_slug():
          continue
        new = person.slug
      changed += 1
      if options['verbosity'] > 1 or dry_run:
        self.stdout.write(f"  {old} -> {new}")
    total = len(people)
    if dry_run:
      self.stdout.write(f"{changed} of {total} slugs would change (dry run, nothing saved).")
    else:
      self.stdout.write(self.style.SUCCESS(f"{changed} of {total} slugs updated."))
