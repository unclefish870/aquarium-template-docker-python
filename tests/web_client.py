"""A web interface of the wired program and a browser for it, for the integration tests.

Django's test client with the CSRF check on, against temporary volumes and a Django database of
its own (UI-04, UI-18).
"""

import json
import logging
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from django.test import Client

from app.bootstrap import Bootstrap
from app.entrypoints.application import Application, StartOptions
from app.entrypoints.web.interface import DjangoInterface
from app.entrypoints.web.serve import WebServer
from app.entrypoints.web.site import Site
from app.entrypoints.web.wsgi import SITE
from app.kernel.paths import AppPaths
from app.modules.jobs import JobList

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse as Response

    from app.entrypoints.web.models import Account

PASSWORD = "correct horse battery"
CODE = "ABCD-EFGH"


def account_model() -> type[Account]:
    from app.entrypoints.web.models import Account  # noqa: PLC0415 - after setup

    return Account


@dataclass
class Web:
    """One web interface and a browser for it."""

    site: Site
    client: Client

    def token(self) -> str:
        """The browser's CSRF token, from its cookie; a page with a form sets it first."""
        name = f"{self.site.app.program.name}_csrf"
        if name not in self.client.cookies:
            self.client.get("/login", follow=True)
        return self.client.cookies[name].value

    def post(self, path: str, data: Mapping[str, str] | None = None, **kwargs: Any) -> Response:
        """A form as a browser sends it, with the CSRF token."""
        return self.client.post(
            path, {"csrfmiddlewaretoken": self.token(), **(data or {})}, **kwargs
        )

    def call(self, path: str, body: Mapping[str, object] | None = None, **kwargs: Any) -> Response:
        """A JSON call of the API as the islands and the app send it, with the CSRF token."""
        return self.client.post(
            path,
            json.dumps(body or {}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.token(),
            **kwargs,
        )

    def sign_in(self, name: str = "anna", password: str = PASSWORD, **more: str) -> Response:
        """The sign-in island's first step (UI-03)."""
        return self.call("/api/v1/sign-in", {"username": name, "password": password, **more})

    def text(self, path: str) -> str:
        response = self.client.get(path)
        assert response.status_code == 200, response.status_code
        return response.content.decode()

    def browser(self) -> Web:
        """Another browser of the same interface."""
        return Web(self.site, client(self.site))

    def wait(self) -> None:
        """Runs the waiting jobs, as the worker process of `serve` would, until none waits."""
        queue = self.site.app.queue
        assert queue is not None
        executor = queue.executor(logging.WARNING)
        deadline = time.monotonic() + 30
        while waiting := self.site.call(JobList, "dir_job", "queued", reverse=True).jobs:
            assert time.monotonic() < deadline, f"jobs still wait: {waiting}"
            executor.run_one(waiting[0].id, lambda: False, tick=0.02)


type WebFactory = Callable[..., Web]


def client(site: Site) -> Client:
    environ: dict[str, Any] = {SITE: site, "HTTP_HOST": "localhost"}
    return Client(enforce_csrf_checks=True, **environ)


def program(paths: AppPaths, environ: Mapping[str, str], **settings: Any) -> Application:
    app = Bootstrap(paths, dict(environ)).start(StartOptions(None, logging.WARNING))
    return replace(app, settings=replace(app.settings, web=replace(app.settings.web, **settings)))


def web_factory(paths: AppPaths) -> WebFactory:
    """Builds the Django interface of the wired program; settings of `web` can be replaced.

    The fixture `web` of conftest.py hands it to the tests.
    """

    def build(
        environ: Mapping[str, str] | None = None,
        *,
        accounts: tuple[str, ...] = ("anna",),
        **settings: Any,
    ) -> Web:
        app = program(paths, environ or {}, **settings)
        session = app.sessions["serve"]
        assert isinstance(session, WebServer)
        interface = DjangoInterface(lambda: app.actions["backup"](reason="migration"))
        code = CODE if app.settings.web.password_setup == "code" else None
        site = WebServer(session.parts, interface).site(app, code)
        interface.application(site)
        for name in accounts:
            staff = name == "anna"  # an administrator, as the first account always is
            account_model().objects.create_user(
                name, password=PASSWORD, is_staff=staff, is_superuser=staff
            )
        return Web(site, client(site))

    return build
