"""A person's slug carries their years (Person.get_slug_source, issue
#503), so a birth or death changing moves it along: the event saved (its
year, its kind, its status), its people added or removed, the event purged.
Person.refresh_slug() writes only the slug - no save(), so nothing else
fires. What these miss (an import, a queryset.update()) `manage.py
update_slugs` puts right."""
from django.db.models.signals import m2m_changed, post_delete, post_save, pre_delete, pre_save
from django.dispatch import receiver

from events.models import Event

LIFE_EVENTS = (Event.Kind.BIRTH, Event.Kind.DEATH)


def refresh_slugs(person_pks):
  from .models import Person
  # Fresh instances: no lifespan cached on them from before the change.
  for person in Person.objects.filter(pk__in=set(person_pks)):
    person.refresh_slug()


@receiver(pre_save, sender=Event)
def remember_kind(sender, instance, **kwargs):
  # A death turned into "other" moves the slug too - the kind before.
  instance._kind_before = (
    Event.objects.filter(pk=instance.pk).values_list('kind', flat=True).first() if instance.pk else None
  )


@receiver(post_save, sender=Event)
def event_saved(sender, instance, raw=False, **kwargs):
  if raw:   # loaddata: update_slugs afterwards
    return
  if instance.kind in LIFE_EVENTS or getattr(instance, '_kind_before', None) in LIFE_EVENTS:
    refresh_slugs(instance.people.values_list('pk', flat=True))


@receiver(m2m_changed, sender=Event.people.through)
def event_people_changed(sender, instance, action, reverse, pk_set, **kwargs):
  """From either side: event.people.add(person) or person.events.add(event).
  A clear has no pk_set: the people are noted before, refreshed after."""
  if action == 'pre_clear':
    if reverse:
      instance._slug_refresh = [instance.pk] if instance.events.filter(kind__in=LIFE_EVENTS).exists() else []
    else:
      instance._slug_refresh = list(instance.people.values_list('pk', flat=True)) if instance.kind in LIFE_EVENTS else []
    return
  if action == 'post_clear':
    refresh_slugs(getattr(instance, '_slug_refresh', []))
    return
  if action not in ('post_add', 'post_remove') or not pk_set:
    return
  if reverse:   # instance is a person, pk_set their events
    if Event.objects.filter(pk__in=pk_set, kind__in=LIFE_EVENTS).exists():
      refresh_slugs([instance.pk])
  elif instance.kind in LIFE_EVENTS:
    refresh_slugs(pk_set)


@receiver(pre_delete, sender=Event)
def note_people(sender, instance, **kwargs):
  # Purged for good: its links go with it, so the people are noted first.
  instance._slug_refresh = list(instance.people.values_list('pk', flat=True)) if instance.kind in LIFE_EVENTS else []


@receiver(post_delete, sender=Event)
def event_deleted(sender, instance, **kwargs):
  refresh_slugs(getattr(instance, '_slug_refresh', []))
