from django.urls import path
from django.views.decorators.http import require_http_methods

from core import relay_views, views

urlpatterns = [
    path("health", views.health),
    path("v1/config", views.config),
    path("v1/identities/<str:pk>", views.identity_info),
    path("v1/posts", views.posts_collection),
    path("v1/posts/<str:post_id>", views.post_resource),
    path("v1/posts/<str:post_id>/vote", views.vote_post),
    path("v1/posts/<str:post_id>/report", views.report_post),
    path("v1/my/posts", views.my_posts),
    path("v1/relay", relay_views.relay_collection),
    path("v1/relay/<str:msg_id>", relay_views.relay_item),
]
