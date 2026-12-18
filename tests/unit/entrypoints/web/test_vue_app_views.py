"""SEC-07, SEC-08: the page of the app names its base path and its nonce, escaped."""

from app.entrypoints.web.assets import BASE_PLACEHOLDER
from app.entrypoints.web.vue_app_views import filled

BUILT = f'<html><head><link rel="icon" href="{BASE_PLACEHOLDER}icon.svg"></head></html>'


def test_the_page_names_the_base_path_where_the_build_left_it_open() -> None:
    page = filled(BUILT, "/aquarium/", "abc123")
    assert '<link rel="icon" href="/aquarium/icon.svg">' in page
    assert '<meta name="aquarium-base" content="/aquarium/">' in page
    assert '<meta name="csp-nonce" content="abc123">' in page


def test_a_base_path_or_nonce_never_leaves_its_attribute() -> None:
    page = filled(BUILT, '/"><script>x()</script>/', '"><b>')
    assert "<script>" not in page
    assert "<b>" not in page
    assert 'href="/&quot;&gt;&lt;script&gt;x()&lt;/script&gt;/icon.svg"' in page
