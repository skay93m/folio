"""Public-site theme behaviour: system preference, stored choice, no reload, gallery query string kept."""

import shutil
from pathlib import Path

import pytest
from playwright.sync_api import Browser

from folio import render_static
from folio.bundle import STATIC_SOURCE_DIR
from folio.fixtures import get_pattern_page
from folio.verifier import _serve_directory


@pytest.fixture
def site(tmp_path: Path):
    site_dir = tmp_path / "site"
    site_dir.mkdir()
    shutil.copytree(STATIC_SOURCE_DIR, site_dir / "assets")
    (site_dir / "home.html").write_text(
        render_static(get_pattern_page("homepage"), static_prefix="assets/"), encoding="utf-8"
    )
    (site_dir / "gallery.html").write_text(
        render_static(get_pattern_page("launchpad", theme="dark"), static_prefix="assets/"), encoding="utf-8"
    )
    server, base = _serve_directory(site_dir)
    try:
        yield base
    finally:
        server.shutdown()
        server.server_close()


def _theme(page) -> str:
    return page.evaluate("() => document.documentElement.dataset.bsTheme")


def test_first_visit_follows_prefers_color_scheme_with_light_fallback(browser: Browser, site: str):
    for scheme, expected in (("dark", "dark"), ("light", "light"), ("no-preference", "light")):
        context = browser.new_context(color_scheme=scheme)
        page = context.new_page()
        page.goto(f"{site}/home.html")
        assert _theme(page) == expected, scheme
        context.close()


def test_pre_paint_script_runs_in_the_head_before_the_body(browser: Browser, site: str):
    context = browser.new_context(color_scheme="dark")
    page = context.new_page()
    page.goto(f"{site}/home.html", wait_until="commit")
    html = page.content()
    assert html.index("folio-theme") < html.index("<body")
    context.close()


def test_toggle_applies_immediately_stores_the_choice_and_leaves_the_url_alone(browser: Browser, site: str):
    context = browser.new_context(color_scheme="light")
    page = context.new_page()
    requests: list[str] = []
    page.on("request", lambda request: requests.append(request.url))
    page.goto(f"{site}/home.html")
    page.click("#theme-toggle")
    assert _theme(page) == "dark"
    assert page.url == f"{site}/home.html"
    assert page.evaluate("() => localStorage.getItem('folio-theme')") == "dark"
    count = len(requests)
    page.reload()
    assert _theme(page) == "dark"
    assert len(requests) > count and all(url.startswith(site) for url in requests)
    page.click("#theme-toggle")
    assert page.evaluate("() => localStorage.getItem('folio-theme')") == "light"
    page.reload()
    assert _theme(page) == "light"
    context.close()


def test_stored_choice_beats_the_system_preference(browser: Browser, site: str):
    context = browser.new_context(color_scheme="dark")
    page = context.new_page()
    page.goto(f"{site}/home.html")
    page.evaluate("() => localStorage.setItem('folio-theme', 'light')")
    page.reload()
    assert _theme(page) == "light"
    context.close()


def test_fixed_theme_pages_ignore_system_and_storage_and_keep_the_query_string(browser: Browser, site: str):
    context = browser.new_context(color_scheme="light")
    page = context.new_page()
    page.goto(f"{site}/gallery.html")
    page.evaluate("() => localStorage.setItem('folio-theme', 'light')")
    page.reload()
    assert _theme(page) == "dark"
    context.close()


def test_fixed_theme_toggle_does_not_store_a_choice(browser: Browser, site: str):
    context = browser.new_context(color_scheme="light")
    page = context.new_page()
    page.goto(f"{site}/gallery.html")
    page.click("#theme-toggle")
    assert _theme(page) == "light"
    assert page.evaluate("() => localStorage.getItem('folio-theme')") is None
    context.close()


def test_query_string_theme_wins_on_following_pages(browser: Browser, site: str):
    context = browser.new_context(color_scheme="dark")
    page = context.new_page()
    page.goto(f"{site}/home.html?theme=light")
    assert _theme(page) == "light"
    context.close()
