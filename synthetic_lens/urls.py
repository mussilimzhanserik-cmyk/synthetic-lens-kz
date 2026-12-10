from django.urls import path
from detector import views

urlpatterns = [
    path("", views.home, name="home"),
    path("api/analyses", views.analyses_api, name="analyses"),
    path("api/detectra", views.detectra, name="detectra"),
    path("api/stats", views.stats, name="stats"),
    path("api/system", views.system, name="system"),
    path("api/visit", views.visit, name="visit"),
]
