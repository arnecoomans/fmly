#!/bin/bash
# fmly: site-specific steps after every update. Run by update.sh
# (cmnsd/resources/update.sh, symlinked in the project root) with the
# virtual environment active, just before the restart. UPDATE_CHANGED=1
# when the pull brought changes. Each step is safe to repeat.
set -e

# The cache table (settings CACHES: the database) - made once, left alone after.
python manage.py createcachetable

# Default pages a new release adds - existing ones (edited in the admin) are left alone.
python manage.py create_default_pages

# Checksums and image sizes: Content.save() sets them for every file now -
# no step needed. After a bulk import of files, or a restore (--all), run
# python manage.py content_checksums by hand.

# Login links that are used, revoked or expired, older than 30 days (cmnsd/login_links.py).
python manage.py login_links_cleanup

# The index of mentions ("mentioned in") keeps itself up to date on every
# save - not needed each update. Run it once for a release that makes a new
# kind of text mentionable (mention_fields) or changes texts in bulk
# (queryset.update, a data migration) - or call it from that migration.
# python manage.py mentions_index

# Delpher newspaper items without their paper's tag: a hint only - counts,
# fetches nothing (the run itself reads Delpher, 15 pages at a time: by hand).
python manage.py delpher_sources --pending
# ... and those without a date (delpher_dates: from the same page title).
python manage.py delpher_dates --pending

# Warnings worth seeing after an update, e.g. a missing OCR language.
python manage.py check
