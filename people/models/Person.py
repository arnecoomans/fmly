import re

from django.contrib.contenttypes.fields import GenericRelation
from django.db import models
from django.conf import settings
from django.urls import reverse
from django.utils.translation import gettext_lazy as _
from django.core.exceptions import ValidationError

from cmnsd.models import MentionableSourceMixin
from cmnsd.models.mixins import (
  TimestampMixin, TokenMixin, StatusMixin, OwnershipMixin,
  VisibilityMixin, SearchableMixin, SlugMixin, EditableRelationsMixin,
)

from cmnsd.models.access import filter_accessible
from core.models import CommentableMixin, Tag

from .PersonManager import PersonManager
from .FamilyShorthand import FamilyShorthand
from .EventShorthand import EventShorthand
from .RelationshipLabel import RelationshipLabel
from .SectionShorthand import SectionShorthand
from .RelativesEditing import RelativesEditing

from cmnsd.api.registry import api_model, api_field

@api_model(search_fields=['given_name', 'called_name', 'last_name', 'married_name', 'nickname', 'biography'], filter_fields=['date_created'])
class Person(MentionableSourceMixin, TimestampMixin, TokenMixin, SlugMixin, StatusMixin, OwnershipMixin, VisibilityMixin,
             FamilyShorthand, EventShorthand, RelationshipLabel, SectionShorthand, CommentableMixin,
             EditableRelationsMixin, RelativesEditing, models.Model):
  class Gender(models.TextChoices):
    MALE = "m", _("male")
    FEMALE = "f", _("female")
    OTHER = "o", _("other")
    UNKNOWN = "x", _("unknown")

  given_name = models.CharField(max_length=255, blank=True, help_text=_("All official first name(s) of the person"))
  called_name = models.CharField(max_length=255, blank=True, help_text=_("The name the person is commonly called by, if different from the given name"))
  last_name = models.CharField(max_length=255, blank=True,  help_text=_("Last name of the person at birth"))
  married_name = models.CharField(max_length=255, blank=True, help_text=_("Married name of the person, if any"))
  nickname = models.CharField(max_length=255, blank=True, help_text=_("Nickname of the person, if any"))

  class FamilyConnection(models.TextChoices):
    FAMILY = 'family', _('family')
    POSSIBLY_FAMILY = 'possibly_family', _('possibly family')
    OUTSIDER = 'outsider', _('outsider')

  gender = models.CharField(max_length=1, choices=Gender.choices, default=Gender.UNKNOWN)

  # How this person relates to the family: in the tree, suspected but not
  # proven (e.g. a namesake whose link isn't found yet), or an outsider -
  # relevant to the archive (an author, a historical figure, a friend) but
  # not related. One model for all three, so "possibly family" can become
  # "family" by changing this field. Filterable in the list API.
  family_connection = api_field(readonly=True)(models.CharField(
    max_length=20, choices=FamilyConnection.choices, default=FamilyConnection.FAMILY,
    help_text=_("How this person relates to the family"),
  ))

  biography =models.TextField(blank=True)
  # Its mentions indexed on save (cmnsd.models.Mention, issue #470).
  mention_fields = ('biography',)

  # Relationships
  private = models.BooleanField(default=False, help_text=_("If checked, this person still appears in the family tree but has no clickable detail page - for people who are part of the tree (e.g. living relatives) but not represented with viewable details"))
  related_user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='person', help_text=_("The user account associated with this person, if any"))

  tags = models.ManyToManyField(Tag, blank=True, related_name='people', help_text=_("Tags for categorizing or labeling this person"))

  objects = PersonManager()
  # Dismissed from a loose end ("fine as it is", dashboard.LooseEndDismissal):
  # the rows go with the item.
  loose_end_dismissals = GenericRelation('dashboard.LooseEndDismissal')

  # Edit mode (cmnsd object_form): block -> form (dotted: people/forms.py
  # imports this model). The page shows person/blocks/<block>.html. Birth
  # and death edit the person's birth/death Event (created when missing).
  # Not here: private and the linked user account - the admin's.
  api_edit_forms = {
    'names': 'people.forms.PersonNamesForm',
    'portrait': 'people.forms.PersonPortraitForm',
    'biography': 'people.forms.PersonBiographyForm',
    'biography_section': 'people.forms.PersonBiographySectionForm',   # one section (?section=<n>, core/sections.py)
    'birth': 'people.forms.PersonBirthForm',
    'death': 'people.forms.PersonDeathForm',
    'gender': 'people.forms.PersonGenderForm',
    'family_connection': 'people.forms.PersonFamilyConnectionForm',
    'visibility': 'people.forms.PersonVisibilityForm',
    'status': 'people.forms.PersonStatusForm',
  }

  # A new person from a picker's "+ new person" dialog (cmnsd object_create)
  # - the same form as /people/new/.
  api_create_form = 'people.forms.PersonCreateForm'

  # Edit mode: tags (EditableRelationsMixin link/unlink). Family links are
  # add_relative/remove_relative (RelativesEditing).
  api_editable_relations = {
    'tags': {'create': {'status': 'p', 'visibility': 'c'}},
  }

  class Meta:
    ordering = ['last_name', 'given_name', 'married_name', 'called_name', 'nickname']
    indexes = [
      models.Index(fields=['last_name', 'given_name']),
      models.Index(fields=['slug']),
    ]
    verbose_name = _("Person")
    verbose_name_plural = _("People")

  def __str__(self):
    return self.get_full_name() or f"Person {self.id}"

  def get_absolute_url(self):
    # private: no address where nobody asks who's looking (the admin's
    # "view on site") - the page itself opens for the person and their
    # parents and staff (people/privacy.py); page_url_for() decides per viewer.
    if self.private:
      return None
    return self.page_url()

  def page_url(self):
    """The page's address, private or not - for code that checked access."""
    return reverse('people:person_detail', kwargs={'token': self.token, 'slug': self.slug})

  @classmethod
  def mention_sources_for(cls, queryset, request):
    """The people among these whose biography this viewer may read as
    "mentioned in": visible, and a private one only for who may open their
    page (people/privacy.py) - as PersonDetailView."""
    from django.db.models import Q
    from cmnsd.models.access import filter_accessible
    from ..privacy import opens_every_private_page, private_pages_open_to
    visible = filter_accessible(queryset, request)
    user = getattr(request, 'user', None)
    if opens_every_private_page(user):
      return visible
    return visible.filter(Q(private=False) | Q(pk__in=private_pages_open_to(user)))

  def mention_reach(self):
    """A private person reaches few - their page opens for them, their
    parents and staff (people/privacy.py) - whatever their visibility
    (cmnsd mention_reach). Else: none, the default rule."""
    if self.private:
      from django.utils.translation import gettext as _
      from cmnsd.models.Mention import OWNER
      return (OWNER, None, _("private"))
    return None

  def mention_url(self, request):
    """A mention's address (cmnsd/markdown/mentions.py): the page, if this
    viewer may open it - else none, and the name shows without a link."""
    return self.page_url_for(getattr(request, 'user', None))

  @staticmethod
  def mention_hidden_text(label):
    """How a mention of a person this viewer may not see reads: the label
    obfuscated, as names elsewhere (initials) - it was typed by the author,
    so it would give the name away."""
    from core.templatetags.visibility import obfuscate_name
    return obfuscate_name(label)

  def page_url_for(self, user):
    """The page's address if this user may open it as far as `private`
    goes - the person themself, their parents and staff (people/privacy.py) -
    else None: their name shows without a link."""
    from ..privacy import may_open_page
    return self.page_url() if may_open_page(self, user) else None

  @classmethod
  def api_filter_q(cls, name, value, request=None):
    """?family_name=Bake (cmnsd.api.filtering - the people list, the API):
    everyone born or married with that name, ignoring case - exact, so a
    prefix is part of it (de Rochemont, not Rochemont). Issue #504.

    ?order= (issue #507) is the list's order, not a filter: made in the
    list template (people/ordering.py). Q() - all - so the API doesn't
    report it as unknown.

    ?added_by=<username>: who that user added (core/filters/added_by.py, #512)."""
    from core.filters.added_by import added_by_q
    added_by = added_by_q(name, value)
    if added_by is not None:
      return added_by
    if name == 'order':
      return models.Q()
    if name != 'family_name':
      return None
    if not value:
      return models.Q()
    return models.Q(last_name__iexact=value) | models.Q(married_name__iexact=value)

  @classmethod
  def api_search_q(cls, term, request=None):
    """Extra free-text search (cmnsd.api.filtering - the people list, the
    pickers, @-mentions, /search/): a word written as initials ("P.W.A.",
    "p. w. a.", "pwa") against the given names (people/names.py)."""
    from ..names import initials_q
    return initials_q(term)

  def get_list_url(self):
    """Where to go when this person is gone for the viewer (set to
    deleted in edit mode - cmnsd object_form)."""
    return reverse('people:person_list')

  def get_full_name(self):
    if not any((self.given_name, self.last_name, self.married_name, self.called_name, self.nickname)):
      return f"{_('person')} {self.id}"
    parts = []
    if self.given_name:
      parts.append(self.given_name)
    if self.nickname:
      parts.append(f"({self.nickname})")
    if self.married_name:
      parts.append(self.married_name)
      if self.last_name:
        parts.append(f"({_('née')} {self.last_name})")
    elif self.last_name:
      parts.append(self.last_name)
    if not parts:
      # given_name/nickname/married_name/last_name were all blank - clean()
      # only requires *one* of the five name fields, so called_name alone
      # must still produce a name here, not silently disappear.
      parts.append(self.called_name)
    return " ".join(parts)

  def get_short_name(self):
    """A shorter version of the name, for use in lists and other places where
    a full name is too long. Uses called_name if available, otherwise
    given_name, otherwise nickname, otherwise married_name, otherwise
    last_name."""
    first_name = self.called_name or self.given_name or self.nickname
    last_name = self.last_name or self.married_name
    # Build from only the truthy parts and join, rather than an f-string
    # with a possible None - get_full_name() does the same for the same
    # reason: f"{None}" renders the literal word "None" (e.g. a person with
    # only last_name set would otherwise produce "None Smith").
    parts = [part for part in (first_name, last_name) if part]
    if not parts:
      return f"{_('person')} {self.id}"
    return " ".join(parts)
  
  def initials(self):
    """First-name/last-name initials, for the avatar fallback when there's no photo."""
    first = self.given_name or self.called_name or self.nickname
    last = self.last_name or self.married_name
    letters = [name[0] for name in (first, last) if name]
    return "".join(letters).upper() or "?"

  def other_parent(self, known_parent):
    """The other recorded parent of self, given an already-known parent -
    e.g. child.other_parent(viewed_person) when grouping a person's
    children by co-parent on the parent's own detail page (see
    CSS_BRIEFING.md section 2). Returns None if there's no other parent
    recorded. Confirmed against real data that no child currently has more
    than 2 recorded parents, so the ambiguous 3+ case shouldn't occur
    today - but this degrades to None (the "not recorded" bucket) rather
    than guessing if it ever does, instead of assuming exactly one match."""
    others = [p for p in self._get_parents_flat() if p.pk != known_parent.pk]
    return others[0] if len(others) == 1 else None

  @api_field(readonly=True)
  def get_tags(self, request=None):
    """This person's tags, filtered to whichever this viewer can see -
    status and visibility (cmnsd filter_accessible), so a deleted tag
    disappears too. Visibility is a filtering concern here, not a per-tag
    rendering check (CSS_BRIEFING.md section 2's Tags subsection): a
    private tag is just absent from this list for a viewer who can't see
    it, so the template never checks tag visibility itself. request=None
    (anonymous/no request) still returns public tags, unlike
    get_relation_to_user() - showing tags is useful without a viewer
    identity; relating to a viewer isn't."""
    return filter_accessible(self.tags.all(), request)

  @api_field(readonly=True)
  def get_star_sign(self, request=None):
    """Their star sign for a viewer who chose "superstitious" in their
    preferences, from an exact birth date - {'symbol', 'name'}, else None
    (people/star_signs.py). An extra: the page loads it after it's shown
    (person/functions/get_star_sign.html), like get_relation_to_user."""
    from django.core.exceptions import ObjectDoesNotExist
    from ..star_signs import person_star_sign
    user = getattr(request, 'user', None)
    if not (user and user.is_authenticated):
      return None
    try:
      if not user.preferences.superstitious:
        return None
    except ObjectDoesNotExist:
      return None
    return person_star_sign(self)

  @property
  def primary_portrait_link(self):
    """The primary content.Portrait (photo + crop) for this person's
    avatar, or None - regardless of who's looking; use content_tags'
    visible_portrait filter to render it. Reads the batch-attached value
    when a list attached one (FamilyShorthand._attach_portraits())."""
    if not hasattr(self, '_primary_portrait_link'):
      from content.models import Portrait
      self._primary_portrait_link = (
        Portrait.objects.filter(person=self, is_primary=True).select_related('content').first()
      )
    return self._primary_portrait_link

  @classmethod
  def comment_targets(cls, queryset):
    # CommentableMixin: a private person has no page, so their comments
    # stay out of the comment list (there's nothing to link to).
    return queryset.filter(private=False)

  # SlugMixin: the slug follows the name and the years (issue #503). It's
  # only for reading - the token finds the person (person/<token>/<slug>/),
  # a stale slug redirects - so it may change: when the names change (here,
  # on save) or a birth or death does (people/signals.py). An open page
  # keeps its address until the next visit. `manage.py update_slugs` brings
  # every slug up to date (after an import, or a new standard).
  slug_follows_source = True

  def get_slug_source(self):
    """Given names, married name, last name at birth, then the year of
    birth and of death where known - no "née", no nickname or called name
    (those only when there's no other name):
    anna-maria-jansen-de-vries-1921-2013. Without a birth year the death
    year stands alone - display only, so that's fine."""
    names = [name for name in (self.given_name, self.married_name, self.last_name) if name]
    if not names:
      names = [self.called_name or self.nickname or f"{self._meta.model_name} {self.pk or ''}"]
    years = []
    if self.pk:   # a new person has no events yet
      years = [str(event.year) for event in (self.birth, self.death) if event and event.year]
    return " ".join(names + years)

  def _slug_matches_source(self, base):
    # SlugMixin accepts base-<n> (a taken slug gets -2, -3); a year would
    # pass for that suffix too - x-1921-2013 against x-1921 once the death
    # is gone. Collisions never get that far: at most three digits.
    return bool(re.fullmatch(rf'{re.escape(base)}(-\d{{1,3}})?', self.slug or ''))

  def refresh_slug(self):
    """Set the slug to the standard if it no longer is - without a save():
    no modified date, no full_clean(), no signals. True when it changed."""
    base = self._slug_base()
    if self._slug_matches_source(base):
      return False
    self.slug = self._generate_unique_slug(base)
    type(self)._default_manager.filter(pk=self.pk).update(slug=self.slug)
    return True

  def save(self, *args, **kwargs):
    # Validate the model before saving
    # Run a full clean, so clean() is called and all field validators are run
    self.full_clean()
    super().save(*args, **kwargs)

  def clean(self):
    # Ensure that at least one of the name fields is provided
    if not any((self.given_name, self.last_name, self.married_name, self.called_name, self.nickname)):
      raise ValidationError(_("A person needs at least one of given names, last name, married name, called name or nickname."))

  # Family relation shortcuts (get_children/get_parents/get_partners/
  # get_siblings) live in FamilyShorthand; event shortcuts
  # (get_birth_event/get_death_event) live in EventShorthand - see those
  # files, not here.
