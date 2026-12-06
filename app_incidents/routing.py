from django.urls import re_path
from app_incidents import consumers

websocket_urlpatterns = [
    re_path(r'ws/incidents/$', consumers.IncidentConsumer.as_asgi()),
]