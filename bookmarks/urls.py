from django.urls import path

from . import views


app_name = "bookmarks"

urlpatterns = [
    path("", views.bookmark_overview, name="overview",),
    path("create/", views.bookmark_create, name="create",),
    path("<int:pk>/", views.bookmark_overview, name="detail",),
    path("<int:pk>/edit/", views.bookmark_edit, name="edit",),
    path("<int:pk>/delete/", views.bookmark_delete, name="delete",),
    path("items/<str:kind>/<int:object_id>/", views.bookmark_membership, name="membership",),
    path("<int:pk>/remove/<str:kind>/<int:object_id>/", views.bookmark_remove_item, name="remove_item",),
]
