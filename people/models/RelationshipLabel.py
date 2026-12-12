from django.db import models
from django.utils.text import format_lazy
from django.utils.translation import gettext_lazy as _

from cmnsd.api.registry import api_field

# How many generations up from either side the label looks for a common
# ancestor. The family is one graph in memory (people/lineage.py), so
# depth costs nothing; the limit is the words: collateral relations beyond
# first cousin (second cousin, "N times removed") are NOT in _LABELS -
# those aren't intuitively understood by most people, so they silently
# return no label rather than guessing wording for them. *Your line*
# (get_line_to_user) has no limit: it names steps without a word too.
MAX_GENERATIONS = 5

# (distance from `person` to the common ancestor, distance from `viewer`
# to the common ancestor) -> (male, female, gender-neutral-or-None).
# Gender-neutral is None where neither English nor Dutch has a standard
# single word for it (sibling in Dutch; aunt/uncle and niece/nephew in
# both) - relationship_to() suppresses the label entirely in that case
# rather than guessing a gendered word or forcing an awkward compound.
# Dutch terms for 4/5 generations (beto-/oud-beto- prefixes) are entered
# as best-known genealogical convention - worth confirming with a native
# speaker when the .po translations actually get filled in, not just
# trusted as-is from a code comment.
_LABELS = {
  (0, 1): (_("father"), _("mother"), _("parent")),
  (0, 2): (_("grandfather"), _("grandmother"), _("grandparent")),
  (0, 3): (_("great-grandfather"), _("great-grandmother"), _("great-grandparent")),
  (0, 4): (_("great-great-grandfather"), _("great-great-grandmother"), _("great-great-grandparent")),
  (0, 5): (_("great-great-great-grandfather"), _("great-great-great-grandmother"), _("great-great-great-grandparent")),
  (1, 0): (_("son"), _("daughter"), _("child")),
  (2, 0): (_("grandson"), _("granddaughter"), _("grandchild")),
  (3, 0): (_("great-grandson"), _("great-granddaughter"), _("great-grandchild")),
  (4, 0): (_("great-great-grandson"), _("great-great-granddaughter"), _("great-great-grandchild")),
  (5, 0): (_("great-great-great-grandson"), _("great-great-great-granddaughter"), _("great-great-great-grandchild")),
  (1, 1): (_("brother"), _("sister"), None),
  (1, 2): (_("uncle"), _("aunt"), None),
  (2, 1): (_("nephew"), _("niece"), None),
  (2, 2): (_("cousin"), _("cousin"), _("cousin")),
}


def label_for(distances, gender):
  """The word for someone (distance from them, distance from the viewer)
  to their closest common ancestor - "grandmother" - by their gender, or
  None where there's none (_LABELS)."""
  entry = _LABELS.get(distances) if distances else None
  if not entry:
    return None
  male, female, neutral = entry
  return male if gender == 'm' else female if gender == 'f' else neutral


class RelationshipLabel(models.Model):
  """
  "What is this person to the current viewer" - e.g. person.relationship_to(
  request.user.person) might return "father". Deliberately bounded (see
  MAX_GENERATIONS/_LABELS): direct line to great-great-great-grandparent/
  -child, siblings, aunt/uncle, niece/nephew, first cousins, and a direct
  partner check - not second cousins, "removed" degrees, half-vs-full
  sibling distinction, step-relations, or in-laws. Shown once per page
  (the profile card), not per relationship-row. The family is one graph
  in memory (people/lineage.py): one query, whatever the depth.

  *Your line* (line_to, get_line_to_user, issue #506): every generation
  between this person and the viewer - unbounded, in-laws too.
  """

  class Meta:
    abstract = True

  def relationship_to(self, viewer, family=None):
    """Full display phrase describing what `self` is to `viewer` - e.g.
    "Your father", or "You" when self IS the viewer (a real, mapped case,
    not just excluded as a non-relation - it's the one relationship that
    needs its own phrasing instead of the "Your X" pattern, so that's
    handled here rather than left for the template to bolt a prefix onto).
    None if there's no viewer, they're unrelated within MAX_GENERATIONS,
    or no gender-appropriate label exists (see _LABELS). `family`: the
    graph (people/lineage.py) if the caller has it - else one query."""
    if not viewer:
      return None
    if viewer.pk == self.pk:
      return _("You")
    from ..lineage import common_ancestor, graph
    family = family or graph()
    if viewer.pk in family.partners.get(self.pk, ()):
      return _("Your partner")
    # Closest shared ancestor wins if multiple exist - always the shortest
    # path, never trying to merge/display multiple simultaneous relations
    # (e.g. a double-cousin scenario).
    found = common_ancestor(family, self.pk, viewer.pk, max_depth=MAX_GENERATIONS)
    if not found:
      return None
    top, mine, theirs = found
    label = label_for((mine[top][0], theirs[top][0]), self.gender)
    if not label:
      return None
    # format_lazy, not an f-string or % - both would force eager
    # evaluation of the still-lazy gettext_lazy() label/prefix, breaking
    # per-request i18n (same gotcha as .capitalize() on a lazy string).
    return format_lazy(_("Your {label}"), label=label)

  @api_field(readonly=True)
  def get_relation_to_user(self, request=None):
    """API/template-callable form of relationship_to() - resolves the
    viewer from request.user.person instead of taking a Person directly.
    Matches the old cmnsd @ajax_function(request=None) signature (see
    cmnsd/docs/claude.md, "Make a model method callable via AJAX") that
    the future dispatch is expected to call methods with, so this is
    ready for that without changes once it exists. Safe for anonymous
    users, no request, or a user with no linked Person - all resolve to
    no viewer, so relationship_to() returns None rather than raising.
    @api_field, not @api_action: this has no side effect, it's a pure
    computed read - @api_action is reserved for things that mutate state."""
    return self.relationship_to(self.viewer_of(request))

  def line_to(self, viewer, family=None):
    """*Your line* (issue #506): the people from this person to `viewer`,
    each {'person', 'with' (a common ancestor's partner, at the top),
    'word' (what they are to the viewer, or None), 'edge' (to the next:
    'up', 'down' or 'partner'), 'is_viewer', 'is_self'} - or [] when
    unrelated. An ancestor's line runs down to the viewer; a descendant's
    starts at the viewer, down to them - the eldest first."""
    from ..lineage import DOWN, UP, graph, line
    if not viewer or viewer.pk == self.pk:
      return []
    steps = line(family or graph(), viewer.pk, self.pk)
    if not steps:
      return []
    pks = {step.pk for step in steps} | {step.with_pk for step in steps if step.with_pk}
    people = self.__class__.objects.in_bulk(pks)
    rows = [{
      'person': people[step.pk], 'with': people.get(step.with_pk),
      'word': label_for(step.distances, people[step.pk].gender), 'edge': step.edge,
      'is_viewer': step.pk == viewer.pk, 'is_self': step.pk == self.pk,
    } for step in steps]
    if all(row['edge'] in (UP, None) for row in rows):
      # Only up: the viewer is the eldest - shown from them down.
      rows.reverse()
      for row, below in zip(rows, rows[1:] + [None]):
        row['edge'] = DOWN if below else None
    return rows

  def line_next(self, viewer, family=None):
    """The pks of who comes next from this person towards `viewer` -
    marked *your line* in the family block: on an ancestor's page the child
    in the line, on a sibling's the shared parent(s). Empty when unrelated."""
    from ..lineage import graph, line
    if not viewer or viewer.pk == self.pk:
      return set()
    steps = line(family or graph(), viewer.pk, self.pk)
    if not steps or len(steps) < 2:
      return set()
    return {pk for pk in (steps[1].pk, steps[1].with_pk) if pk}

  @staticmethod
  def viewer_of(request):
    """The person linked to the signed-in user, or None."""
    user = getattr(request, 'user', None)
    if not user or not getattr(user, 'is_authenticated', False):
      return None
    return getattr(user, 'person', None)

  @api_field(readonly=True)
  def get_line_to_user(self, request=None):
    """*Your line*, rendered by person/functions/get_line_to_user.html
    (loaded after the page, like get_relation_to_user). The value itself
    is only how many steps it has - never names: the API returns the raw
    value too, and the template is what decides who's shown how."""
    rows = self.line_to(self.viewer_of(request))
    return len(rows) - 1 if rows else None
