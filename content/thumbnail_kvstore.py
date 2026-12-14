"""
sorl-thumbnail's key-value store, safe for parallel requests
(THUMBNAIL_KVSTORE in settings).

Thumbnails have an address of their own (content:thumbnail, a size each),
so a page showing a new picture in two or three sizes asks for them at
the same time - each request records the picture (the source) and then
its thumbnail. sorl's cached DB store remembers "not known" in the cache
too (EMPTY_VALUE): a request that looked the source up just before another
stored it can write that "not known" over the record, after which the
other's thumbnail is refused - ThumbnailError "Cannot add thumbnails for
source ... that is not in kvstore", an error page with THUMBNAIL_DEBUG
on, a missing picture without.

Here the source is then stored again and the thumbnail added once more.
"""

from sorl.thumbnail.helpers import ThumbnailError
from sorl.thumbnail.kvstores.cached_db_kvstore import KVStore as CachedDBKVStore


class KVStore(CachedDBKVStore):
  def set(self, image_file, source=None):
    try:
      super().set(image_file, source)
    except ThumbnailError:
      if source is None:
        raise
      super().set(source)              # its record, over a parallel request's "not known"
      super().set(image_file, source)
