from django.urls import path

from hello_django.api import views

# No trailing slashes, unlike most Django projects: the routes match the other two services.
# (Django's /hello -> /hello/ redirect comes from CommonMiddleware, which is not installed.)
urlpatterns = [
    path("hello", views.hello),
    path("healthz", views.healthz),
    path("chain", views.chain),
]
