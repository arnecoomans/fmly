from .delpher_sources import Command as DelpherSources


class Command(DelpherSources):
  tagged_only = True
  pending_text = 'to check'
  command_name = 'delpher_sources_check'
  help = (
    "Check the items with a Delpher newspaper source that have a paper's tag "
    "(under 'Krant') against the Delpher page: one with another paper's tag "
    "is reported - check it by hand, nothing is changed on it; a tag with "
    "the paper's long name is renamed to the short one. The same options as "
    "delpher_sources (which tags the items without one): at most 15 pages a "
    "run (--limit), in batches with --start N (the summary gives N), "
    "--dry-run changes nothing."
  )
