"""
"Added by": a list narrowed to what one user added (issue #512) - the links
from the box on a person's page who uses the site (people/contributions.py)
to their photos & documents, people, events, comments and notes.

?added_by=<username>: each list's model takes it in its api_filter_q (cmnsd/
api/filtering.py - filter_fields can't hold a relation), or the view filters
on it itself (comments, notes). This names the user for the chip on the
list, and makes the addresses. Like added.py's period (core/filters).
"""

from urllib.parse import urlencode

from django.contrib.auth import get_user_model
from django.db.models import Q

PARAM = 'added_by'


def added_by_q(name, value):
  """For a model's api_filter_q: Q for ?added_by= - Q() when empty (no
  filter), None for another parameter."""
  if name != PARAM:
    return None
  return Q(user__username=value) if value else Q()


def added_by_user(request):
  """The user the address narrows the list to, or None."""
  username = (request.GET.get(PARAM) or '').strip()
  if not username:
    return None
  return get_user_model().objects.filter(username=username).first()


def user_name(user):
  """How a user is named on the site: as the person they are in the archive
  (Person.related_user), else their name, else their username."""
  person = getattr(user, 'person', None)
  if person is not None:
    return person.get_full_name()
  return user.get_full_name() or user.username


def added_by_url(base, user, **extra):
  return f'{base}?{urlencode({**extra, PARAM: user.username})}'


def added_by_filter(request):
  """For a list's chip (core/filters chip()) when the address narrows it to
  a user, else None."""
  from . import chip
  username = (request.GET.get(PARAM) or '').strip()
  if not username:
    return None
  user = added_by_user(request)
  return chip(request, (PARAM,), user_name(user) if user else username)
