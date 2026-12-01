"""The consent page of an MCP client (UI-03, MCP-05, SEC-09).

Building block `external-access`. django-oauth-toolkit's authorization endpoint `/o/authorize/`
checks what the client asks (its client ID, the redirect address, PKCE with S256, the resource);
this subclass shows the program's own island instead of the toolkit's page: which client asks, the
host it sends the user back to, where the client came from, the user, the roles they may give it
(within their own, never `admin`) and when it expires, 90 days preselected. Signed out, the login
middleware leads to the sign-in and back here.

"Allow" creates the user's MCP connection with that client, or replaces the one there is, and
needs a fresh confirmation of the password like every access a user creates (SEC-09): the island
asks for it first. The toolkit then sends the user back to the client with a code, bound to this
program's `/mcp` (RFC 8707). "Deny" sends the client `access_denied`.
"""

from http import HTTPStatus

# Any (QUA-02): Django's template context and the toolkit's view arguments.
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

from django import forms
from django.http import HttpRequest, HttpResponse
from oauth2_provider.forms import AllowForm
from oauth2_provider.settings import oauth2_settings
from oauth2_provider.views import AuthorizationView

from app.entrypoints.web.accounts import CONFIRMATION_SECONDS, confirmed, requester
from app.entrypoints.web.base_path import base_of, below
from app.entrypoints.web.islands import island_page
from app.entrypoints.web.middleware import error_page
from app.entrypoints.web.protection import CONTENT_SECURITY_POLICY
from app.entrypoints.web.wsgi import site
from app.kernel.errors import AppError
from app.modules.accounts.accesses import DEFAULT_DAYS, MAX_DAYS, ClientConsent, Door
from app.platform.orm import retried

# The one method of PKCE a client may use (RFC 9700).
S256 = "S256"
# The fields of the toolkit's form the island sends back unchanged.
FORWARDED = (
    "redirect_uri",
    "client_id",
    "state",
    "response_type",
    "code_challenge",
    "code_challenge_method",
    "resource",
)


class ConsentForm(AllowForm):  # type: ignore[misc]  # the toolkit has no types
    """The toolkit's form with the expiry: days, or never."""

    days = forms.IntegerField(required=False, min_value=1, max_value=MAX_DAYS)
    never = forms.BooleanField(required=False)


class Consent(AuthorizationView):  # type: ignore[misc]  # the toolkit has no types
    """`/o/authorize/` with the consent island; every request shows it, none skips it."""

    form_class = ConsentForm

    def get(self, request: HttpRequest, *args: object, **kwargs: object) -> HttpResponse:
        """The page, after the toolkit checked the client's request.

        A client cannot skip the page by asking `approval_prompt=auto`: every sign-in is a
        user's consent.
        """
        shown = request.GET.copy()
        shown.pop("approval_prompt", None)
        request.GET = shown  # type: ignore[assignment]  # Django types it as never changed
        answer: HttpResponse = super().get(request, *args, **kwargs)
        return answer

    def render_to_response(self, context: dict[str, Any], **response_kwargs: Any) -> HttpResponse:
        """The island, or the error page when the toolkit refused the client or its address."""
        request = self.request
        t = site(request).translator
        error = context.get("error")
        application = context.get("application")
        if error is not None or application is None:
            reason = getattr(error, "description", None) or t.text("web.error.400")
            status = response_kwargs.get("status", HTTPStatus.BAD_REQUEST)
            return error_page(request, status, t.text("web.consent.invalid", reason=reason))
        resources = str(context.get("resource") or "").split()
        if not all(_for_mcp(request, resource) for resource in resources):
            back = _back_to_client(request, context, "invalid_target", "It signs in for /mcp only.")
            refused: HttpResponse = self.redirect(back, application)
            return refused
        if context.get("code_challenge_method") != S256:  # RFC 9700: never `plain`
            back = _back_to_client(request, context, "invalid_request", "PKCE with S256 only.")
            plain: HttpResponse = self.redirect(back, application)
            return plain
        redirect = str(context["redirect_uri"])
        page = island_page(request, "consent", "web.consent.title", _start(request, context))
        # The browser follows the answer to the form to the client's address (UI-03).
        page._csp_config = {  # type: ignore[attr-defined]  # what Django's csp_override sets
            **CONTENT_SECURITY_POLICY,
            "form-action": ("'self'", _origin(redirect)),
        }
        return page

    def form_valid(self, form: ConsentForm) -> HttpResponse:
        """Connects the client with the chosen role and expiry, then lets the toolkit answer."""
        data = form.cleaned_data
        if not data.get("allow"):
            answer: HttpResponse = super().form_valid(form)
            return answer
        request = self.request
        web = site(request)
        t = web.translator
        if not confirmed(request):  # the island confirms first; a page left open too long
            return error_page(request, HTTPStatus.FORBIDDEN, t.text("web.consent.confirm_first"))
        resources = str(data.get("resource") or "").split()
        if not all(_for_mcp(request, resource) for resource in resources):
            return error_page(request, HTTPStatus.BAD_REQUEST, t.text("web.error.400"))
        # A client that names no resource gets a token for `/mcp` all the same (RFC 8707).
        mcp = below(base_of(request), Door.MCP.value)
        data["resource"] = " ".join(resources) or request.build_absolute_uri(mcp)
        connect = web.parts.connect
        if connect is None:
            return error_page(request, HTTPStatus.NOT_FOUND)
        try:
            return self._connected(form, connect)
        except AppError as refused:
            text = t.text(f"error.{refused.message_key}", **refused.params)
            return error_page(request, HTTPStatus.BAD_REQUEST, text)

    def _connected(self, form: ConsentForm, connect: ClientConsent) -> HttpResponse:
        """Connects the client and lets the toolkit answer with a code, or neither.

        The toolkit checks the request once more while it answers; when it refuses, the
        connection made for it, and the one it replaced, go back to what they were.
        """
        data = form.cleaned_data

        def connected() -> HttpResponse:  # one transaction, run again after a conflict
            connect.allow(
                str(data["client_id"]),
                role=str(data["scope"]),
                days=None if data.get("never") else data.get("days") or DEFAULT_DAYS,
                never=bool(data.get("never")),
                requester=requester(self.request),
            )
            allowed: HttpResponse = super(Consent, self).form_valid(form)
            if "code" not in parse_qs(urlsplit(allowed.get("Location", "")).query):
                raise _Undone(allowed)
            return allowed

        try:
            return retried(connected)
        except _Undone as undone:
            return undone.answer


class _Undone(Exception):  # noqa: N818 - no error: it carries the toolkit's answer out
    """Rolls the connection back when the toolkit gives no code."""

    def __init__(self, answer: HttpResponse) -> None:
        super().__init__()
        self.answer = answer


def _start(request: HttpRequest, context: dict[str, Any]) -> dict[str, object]:
    """What the island shows and sends back."""
    web = site(request)
    application = context["application"]
    user = request.user.get_username()
    connect = web.parts.connect
    roles = () if connect is None else connect.roles(user)
    accesses = web.parts.accesses
    existing = None if accesses is None else accesses.connection(user, application.client_id)
    cimd = application.registration_source == application.RegistrationSource.CIMD
    redirect = urlsplit(str(context["redirect_uri"]))
    return {
        "client": application.name or application.client_id,
        "host": redirect.netloc,
        "resource": _resource_host(request, context),
        "origin": application.client_id if cimd else None,
        "user": user,
        "roles": [{"name": role.name, "admin_level": role.admin_level} for role in roles],
        "days": DEFAULT_DAYS,
        "replaces": None if existing is None else existing.name,
        "confirmed": confirmed(request),
        "confirmation_minutes": CONFIRMATION_SECONDS // 60,
        "action": request.path,
        "form": {name: str(context.get(name) or "") for name in FORWARDED},
    }


def _for_mcp(request: HttpRequest, resource: str) -> bool:
    """Whether a resource indicator names this program's `/mcp`: the one resource it signs for.

    Below a reverse proxy's base path (SEC-07) that is `/aquarium/mcp` alone: `/mcp` on a host
    name shared with other programs may be another's. Directly at the container it is `/mcp`.
    The host is the one the browser came by or a name of `web.allowed_hosts`, on any port (MCP
    has its own): a token for another server's `/mcp` would work here too (RFC 8707).
    """
    parts = urlsplit(resource)
    return (
        parts.scheme in {"https", "http"}
        and parts.path.rstrip("/") == below(base_of(request), Door.MCP.value)
        and _ours(request, parts.hostname or "")
    )


def _ours(request: HttpRequest, host: str) -> bool:
    """Whether a host name is this program's: the request's own, or one of `web.allowed_hosts`.

    Unlike the host check of a request, any IP address is not enough: only the one in use.
    """
    name = host.lower().rstrip(".")
    own = (urlsplit(f"//{request.get_host()}").hostname or "").rstrip(".")
    return bool(name) and (name == own or name in site(request).allowed_hosts)


def _resource_host(request: HttpRequest, context: dict[str, Any]) -> str:
    """The host the client gets a token for: that of its resource, else the request's own."""
    resources = str(context.get("resource") or "").split()
    return urlsplit(resources[0]).netloc if resources else request.get_host()


def _back_to_client(
    request: HttpRequest, context: dict[str, Any], error: str, description: str
) -> str:
    """The client's checked address with an error (RFC 6749 4.1.2.1), its state and issuer."""
    answer = {"error": error, "error_description": description}
    if context.get("state"):
        answer["state"] = str(context["state"])
    # RFC 9207: the issuer of the metadata, as the toolkit names it on the way back with a code
    answer["iss"] = oauth2_settings.oauth2_authorization_server_issuer(request)
    address = str(context["redirect_uri"])
    return f"{address}{'&' if '?' in address else '?'}{urlencode(answer)}"


def _origin(uri: str) -> str:
    """The origin of an address, for the policy of the form's target."""
    parts = urlsplit(uri)
    return f"{parts.scheme}://{parts.netloc}"
