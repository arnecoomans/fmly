#!/bin/bash
# fmly: local steps after pulling production data. Run by pato.sh with the
# virtual environment active, after loaddata - on any machine that pulls
# production data (a laptop, an acceptance environment).
# Each step is safe to repeat.
set -e

# sorl-thumbnail's cache (settings CACHES: the django_cache table). pato's
# flush empties thumbnail_kvstore (left out of the dump) but not the cache
# table, so the cache keeps describing thumbnails that were never copied
# (media/cache/ is excluded) and pictures the table no longer has: missing
# thumbs, and ThumbnailError "Cannot add thumbnails for source ... that is
# not in kvstore". Cleared, sorl rebuilds both as pages ask for them.
# `thumbnail clear` isn't enough: it only clears what the (empty) table lists.
echo "Clearing the cache (sorl-thumbnail)..."
python manage.py shell -c "from django.core.cache import cache; cache.clear()"
