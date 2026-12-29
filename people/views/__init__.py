from .PersonDetailView import PersonDetailView, person_redirect
from .PersonListView import PersonListView
from .PersonCreateView import PersonCreateView
from .similar import person_similar
from .FamilyTreeView import FamilyTreeView

__all__ = [
  'FamilyTreeView',
  'PersonCreateView',
  'PersonDetailView',
  'PersonListView',
  'person_redirect',
  'person_similar',
]
