from django.urls import path

from . import views

app_name = 'people'

urlpatterns = [
  # person/<token>/<slug>/ - the token finds the person, the slug is for
  # reading (it follows the name and years). person/<token>/ redirects.
  path('person/<str:token>/<slug:slug>/', views.PersonDetailView.as_view(), name='person_detail'),
  path('person/<str:key>/', views.person_redirect, name='person_redirect'),
  path('people/', views.PersonListView.as_view(), name='person_list'),
  path('people/tree/', views.FamilyTreeView.as_view(), name='family_tree'),
  path('people/tree/possibly-family/', views.FamilyTreeView.as_view(connection='possibly_family'), name='family_tree_possibly'),
  path('people/new/', views.PersonCreateView.as_view(), name='person_create'),
  path('people/similar/', views.person_similar, name='person_similar'),
]
