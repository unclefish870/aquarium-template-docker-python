"""How many queries the busiest calls make (DAT-14): a new one, a loop of them, shows here.

The numbers are what the calls need now; a change that lowers one lowers the number here too.
Every signed-in request reads the versions of what the processes keep in memory, in one query; its
session, its account, its role and the stored settings come from the caches (platform/versions.py).
"""

from datetime import UTC, datetime

from django.db import connection
from django.test.utils import CaptureQueriesContext

from app.kernel.paths import AppPaths
from app.modules.jobs.adapters.django_jobs import DjangoJobStore
from app.platform.config_files import ConfigFiles
from databases import REGISTER, SEALER
from web_client import Web, WebFactory

# What every signed-in request reads before its own work: the versions.
SIGNED_IN = 1


def _queries(browser: Web, path: str) -> int:
    client = browser.client
    client.get(path)  # once, so that nothing of the first call counts
    with CaptureQueriesContext(connection) as captured:
        assert client.get(path).status_code == 200
    return len(captured.captured_queries)


def test_the_busiest_calls_read_a_known_number_of_times(web: WebFactory) -> None:
    browser = web()
    browser.sign_in()
    assert _queries(browser, "/app/jobs") == SIGNED_IN  # a page of the app: nothing more
    assert _queries(browser, "/api/v1/dir/job") == SIGNED_IN + 1
    assert _queries(browser, "/api/v1/events?after=0") == SIGNED_IN + 1
    # a setting from the process's cache and the version of its subject, which a change names
    # (If-Match, UI-18); reading it writes no audit entry (LOG-14)
    assert _queries(browser, "/api/v1/set?key=log.level") == SIGNED_IN + 1
    # the jobs per hour, the activity, the account cleanups still due
    assert _queries(browser, "/api/v1/status") == SIGNED_IN + 3


def test_the_fair_order_reads_twice_whatever_waits(web: WebFactory, paths: AppPaths) -> None:
    """DAT-10: the heads of every share in one query, their jobs in a second one."""
    web()
    store = DjangoJobStore(
        ConfigFiles(paths.config).below("locks"), lambda: datetime.now(UTC), SEALER, REGISTER
    )
    for actor in ("anna", "ben", None):
        for _ in range(3):
            store.enqueue(
                "backup", {"n": actor}, task=None, actor=actor, way="api", time_limit=None
            )
    with CaptureQueriesContext(connection) as captured:
        heads = store.heads(datetime.now(UTC))
    assert len(heads) == 3
    assert len(captured.captured_queries) == 2
