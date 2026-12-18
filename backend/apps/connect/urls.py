from django.urls import path
from . import views

urlpatterns = [
    path("status/", views.connect_status_view, name="connect-status"),
    path("mode/", views.connect_mode_view, name="connect-mode"),
    path("enroll/", views.connect_enroll_view, name="connect-enroll"),
    path("disconnect/", views.connect_disconnect_view, name="connect-disconnect"),
    path("revoke/", views.connect_revoke_view, name="connect-revoke"),
    path("consent/approve/", views.connect_consent_approve_view, name="connect-consent-approve"),
    path("consent/deny/", views.connect_consent_deny_view, name="connect-consent-deny"),
]
