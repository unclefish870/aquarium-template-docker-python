"""The addresses of the pages (UI-04) and of the HTTP API (UI-18)."""

from django.urls import URLPattern, URLResolver, path

# aquarium:begin block external-access
from oauth2_provider import views as toolkit
from oauth2_provider.views.dynamic_client_registration import (
    DynamicClientRegistrationManagementView,
)

# aquarium:end block external-access
from app.catalog.commands import COMMANDS
from app.entrypoints.web import (
    api,
    islands,
    openapi,
    public_files,
    sign_in,
    transfer,
    views,
    vue_app_views,
)
from app.entrypoints.web.api_calls import api_commands
from app.entrypoints.web.api_calls import path as api_path
from app.entrypoints.web.outside import clients, consent  # aquarium:block external-access

# aquarium:begin block external-access
# django-oauth-toolkit's addresses for the accesses from outside (UI-18, MCP-05): the token, its
# revocation, the consent page of the authorization code, the registration of an MCP client
# (RFC 7591, 7592), and the metadata at the root (RFC 8414, RFC 9728): of the API, and in the path
# form of `/mcp` too, for a reverse proxy that sends only `/mcp` to MCP's port. Neither the
# toolkit's management pages, nor OIDC or the device flow.
_TOOLKIT = [
    path("o/authorize/", consent.Consent.as_view(), name="authorize"),
    path("o/token/", toolkit.TokenView.as_view(), name="token"),
    path("o/revoke_token/", toolkit.RevokeTokenView.as_view(), name="revoke-token"),
    path("o/register/", clients.Registration.as_view(), name="dcr-register"),
    path(
        "o/register/<str:client_id>/",
        DynamicClientRegistrationManagementView.as_view(),
        name="dcr-register-management",
    ),
    path(
        ".well-known/oauth-authorization-server",
        clients.ServerMetadata.as_view(),
        name="oauth-server-metadata",
    ),
    path(
        ".well-known/oauth-protected-resource",
        toolkit.OAuthProtectedResourceMetadataView.as_view(),
        name="oauth-resource-metadata",
    ),
    path(
        ".well-known/oauth-protected-resource/mcp",
        toolkit.OAuthProtectedResourceMetadataView.as_view(),
        name="oauth-resource-metadata-mcp",
    ),
]
# aquarium:end block external-access
urlpatterns: list[URLPattern | URLResolver] = [
    # The toolkit names its addresses in its own namespace, as its metadata looks them up.
    path("", (_TOOLKIT, "oauth2_provider", "oauth2_provider")),  # aquarium:block external-access
    path("health", views.health, name="health"),
    path("metrics", views.metrics, name="metrics"),
    path("llms.txt", views.llms, name="llms"),
    path("icon.svg", public_files.icon, name="icon"),
    path("icon-alert.svg", public_files.icon_alert, name="icon_alert"),
    # aquarium:begin block installable-app
    path("manifest.webmanifest", public_files.app_manifest, name="app_manifest"),
    path("app-icons/<str:name>", public_files.app_icon, name="app_icon"),
    # aquarium:end block installable-app
    path("", views.index, name="index"),
    path("login", islands.login, name="login"),
    path("setup", islands.setup, name="setup"),
    path("logged-out", islands.logged_out, name="logged_out"),
    path("logout", sign_in.logout, name="logout"),
    path("app/sw.js", vue_app_views.service_worker, name="service_worker"),
    path("app/", vue_app_views.page, name="vue_app"),
    path("app/<path:view>", vue_app_views.page, name="vue_app_view"),
    path(openapi.DOCUMENT_PATH[1:], api.document, name="api_openapi"),
    path(openapi.CONFIRMATION_PATH[1:], api.confirmation, name="api_confirmation"),
    path(openapi.EVENTS_PATH[1:], api.events, name="api_events"),
    path(openapi.TEXTS_PATH[1:], api.texts, name="api_texts"),
    path(openapi.SESSION_PATH[1:], api.session, name="api_session"),
    path(openapi.DEFINITION_PATH[1:], api.settings_definition, name="api_settings_definition"),
    path(openapi.JOBS_PATH[1:].replace("{job}", "<int:job>"), api.job_status, name="api_job"),
    path(
        openapi.OUTPUT_PATH[1:].replace("{job}", "<int:job>"), api.job_output, name="api_job_output"
    ),
    path(openapi.ACTIVITY_PATH[1:], api.activity, name="api_activity"),
    path(openapi.VITALS_PATH[1:], api.vitals, name="api_vitals"),
    path(openapi.ERRORS_PATH[1:], api.browser_errors, name="api_errors"),
    path(openapi.ABOUT_PATH[1:], api.about, name="api_about"),
    path(openapi.WORKBENCH_PATH[1:], api.workbench, name="api_workbench"),
    path(openapi.SIGN_IN_PATH[1:], sign_in.password, name="api_sign_in"),
    # aquarium:begin block two-factor
    path(openapi.SIGN_IN_CODE_PATH[1:], sign_in.code, name="api_sign_in_code"),
    path(openapi.SIGN_IN_ENROLL_PATH[1:], sign_in.enroll, name="api_sign_in_enroll"),
    # aquarium:end block two-factor
    path(openapi.SETUP_PATH[1:], sign_in.setup, name="api_setup"),
    path(openapi.SETUP_CODE_PATH[1:], sign_in.setup_code, name="api_setup_code"),
    path(openapi.SETUP_CHECK_PATH[1:], sign_in.setup_check, name="api_setup_check"),
    path(openapi.SETUP_RESTORE_PATH[1:], sign_in.setup_restore, name="api_setup_restore"),
    path(openapi.SETUP_PREVIEW_PATH[1:], sign_in.setup_preview, name="api_setup_preview"),
    path(
        openapi.SETUP_RESTORED_PATH[1:].replace("{job}", "<int:job>"),
        sign_in.setup_restored,
        name="api_setup_restored",
    ),
    path(openapi.UPLOADS_PATH[1:], transfer.uploads, name="api_uploads"),
    path(
        openapi.UPLOAD_PATH[1:].replace("{upload}", "<str:upload>"),
        transfer.upload,
        name="api_upload",
    ),
    path(openapi.SETUP_UPLOADS_PATH[1:], transfer.setup_uploads, name="api_setup_uploads"),
    path(
        openapi.SETUP_UPLOAD_PATH[1:].replace("{upload}", "<str:upload>"),
        transfer.setup_upload,
        name="api_setup_upload",
    ),
    path(
        openapi.DOWNLOAD_PATH[1:]
        .replace("{purpose}", "<str:purpose>")
        .replace("{key}", "<path:key>"),
        transfer.download,
        name="api_download",
    ),
    # One address per catalog command, so that an unknown one is a 404 like any other.
    *(
        path(api_path(command)[1:], api.command, {"key": command.key}, name=f"api_{command.key}")
        for command in api_commands(COMMANDS)
    ),
]

handler400 = views.bad_request
handler403 = views.forbidden
handler404 = views.not_found
handler500 = views.server_error
