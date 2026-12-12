"""Typed contracts, templates and behaviour of the ten catalogue seed elements."""

import shutil
from pathlib import Path

import pytest
from playwright.sync_api import Browser

import folio
from folio.catalogue import get_catalogue_entries
from folio.fixtures import get_pattern_page
from folio.renderer import render_static
from folio.verifier import _serve_directory, scan_html_static

SEED_ELEMENTS = {
    "eyebrow",
    "band",
    "index-row",
    "step-list",
    "link-card",
    "app-shell",
    "login-screen",
    "kpi-strip",
    "drawer",
    "status-list",
}


def test_catalogue_holds_the_ten_seed_elements_and_no_excluded_ones():
    ids = {entry.id for entry in get_catalogue_entries()}
    assert SEED_ELEMENTS <= ids
    for excluded in ("settings", "chat-thread", "progress-bar", "quarantine-panel"):
        assert excluded not in ids


@pytest.mark.parametrize("key", ["app", "login"])
def test_new_gallery_pages_render_and_pass_static_checks(key):
    html = render_static(get_pattern_page(key))
    assert scan_html_static(html, f"{key}.html") == []


def test_index_row_and_link_card_reject_multi_line_captions_and_bad_kinds():
    with pytest.raises(ValueError, match="single line"):
        folio.IndexRow(title="T", caption="one\ntwo", href="/")
    with pytest.raises(ValueError, match="at most"):
        folio.IndexRow(title="T", caption="x" * 201, href="/")
    with pytest.raises(ValueError, match="kind"):
        folio.LinkCard(kind="Post", title="T", caption="c", href="/")
    assert folio.LinkCard(kind="Essay", title="T", caption="c", href="/").kind == "Essay"


def test_eyebrow_number_and_band_id_are_validated():
    with pytest.raises(ValueError, match="digits"):
        folio.Eyebrow(label="About", number="one")
    with pytest.raises(ValueError, match="dialog ID"):
        folio.Band(id="two words", number="01", label="About", heading="A heading")


def test_app_shell_allows_one_current_item_and_needs_navigation():
    user = folio.UserMenu(name="Sam")
    with pytest.raises(ValueError, match="at least one"):
        folio.AppShell(product_name="App", nav=(), user=user)
    with pytest.raises(ValueError, match="at most one"):
        folio.AppShell(
            product_name="App",
            nav=(folio.NavItem("A", "/a", current=True), folio.NavItem("B", "/b", current=True)),
            user=user,
        )


def test_status_list_keeps_groups_unique_and_in_order():
    active = folio.StatusGroup("active", "Active")
    parked = folio.StatusGroup("parked", "Parked")
    finished = folio.StatusGroup("finished", "Finished")
    assert folio.StatusList("Projects", (active, parked, finished)).groups[0].key == "active"
    with pytest.raises(ValueError, match="ordered"):
        folio.StatusList("Projects", (parked, active))
    with pytest.raises(ValueError, match="repeat"):
        folio.StatusList("Projects", (active, active))
    with pytest.raises(ValueError, match="key"):
        folio.StatusGroup("archived", "Archived")


def test_kpi_strip_bounds_and_accent():
    item = folio.KpiItem("Spent", "10")
    with pytest.raises(ValueError, match="between one and six"):
        folio.KpiStrip("Figures", ())
    with pytest.raises(ValueError, match="between one and six"):
        folio.KpiStrip("Figures", (item,) * 7)
    with pytest.raises(ValueError, match="accent"):
        folio.KpiItem("Spent", "10", accent="pink")


def test_app_screen_status_items_may_only_open_its_own_drawer():
    page = get_pattern_page("app")
    bad = folio.StatusItem("X", "Open", drawer_id="other-drawer")
    with pytest.raises(ValueError, match="own drawer"):
        folio.AppScreen(
            eyebrow=page.eyebrow,
            title=page.title,
            intro=page.intro,
            shell=page.shell,
            kpis=page.kpis,
            status_list=folio.StatusList("S", (folio.StatusGroup("active", "Active", (bad,)),)),
            drawer=page.drawer,
        )


def test_app_header_marks_the_current_page_and_the_login_gate_is_required():
    app_html = render_static(get_pattern_page("app"))
    assert 'aria-current="page"' in app_html
    assert "sk-user-menu" in app_html
    login_html = render_static(get_pattern_page("login"))
    assert "data-folio-consent" in login_html
    assert 'id="login-consent"' in login_html and "required" in login_html


@pytest.fixture
def site(tmp_path: Path):
    from folio.bundle import STATIC_SOURCE_DIR

    site_dir = tmp_path / "site"
    site_dir.mkdir()
    shutil.copytree(STATIC_SOURCE_DIR, site_dir / "assets")
    for key in ("app", "login", "homepage", "reading"):
        (site_dir / f"{key}.html").write_text(
            render_static(get_pattern_page(key), static_prefix="assets/"), encoding="utf-8"
        )
    server, base = _serve_directory(site_dir)
    try:
        yield base
    finally:
        server.shutdown()
        server.server_close()


def test_consent_gate_submit_stays_enabled_and_native_validation_blocks_it(browser: Browser, site: str):
    page = browser.new_page()
    page.goto(f"{site}/login.html")
    submit = page.locator("[data-folio-consent-submit]")
    assert submit.is_enabled()
    assert page.locator("[data-folio-consent-hint]").is_hidden()
    submit.focus()
    assert page.evaluate("document.activeElement.matches('[data-folio-consent-submit]')")
    page.locator("form[data-folio-consent-form] input:not([type=password]):not([type=checkbox])").first.fill("user")
    page.fill("#login-password", "secret")
    blocked = page.evaluate(
        "(() => { const f = document.querySelector('[data-folio-consent-form]'); return !f.checkValidity(); })()"
    )
    assert blocked
    submit.click()
    assert page.locator("[data-folio-consent-hint]").is_visible()
    assert page.url.endswith("login.html")
    page.check("#login-consent")
    assert submit.is_enabled()
    assert page.locator("[data-folio-consent-hint]").is_hidden()
    page.close()


def test_one_drawer_opens_from_any_row_and_closes_on_escape(browser: Browser, site: str):
    page = browser.new_page()
    page.goto(f"{site}/app.html")
    assert page.locator("dialog.sk-drawer").count() == 1
    page.get_by_role("button", name="Details for Import review").click()
    assert page.get_by_role("dialog", name="Item details").is_visible()
    page.keyboard.press("Escape")
    assert not page.get_by_role("dialog").is_visible()
    page.close()


def test_user_menu_closes_on_escape_and_outside_click(browser: Browser, site: str):
    page = browser.new_page()
    page.goto(f"{site}/app.html")
    page.locator(".sk-user-menu summary").click()
    assert page.locator(".sk-user-menu[open]").count() == 1
    page.keyboard.press("Escape")
    assert page.locator(".sk-user-menu[open]").count() == 0
    page.locator(".sk-user-menu summary").click()
    page.locator("h1").click()
    assert page.locator(".sk-user-menu[open]").count() == 0
    page.close()


def test_homepage_sample_text_describes_settled_type_roles():
    from folio.fixtures import build_homepage

    text = " ".join(build_homepage().statement_paragraphs)
    assert "Serif display headings and Reading prose" in text
    assert "Sans body and UI" in text
    assert "Mono eyebrows" in text
    assert "Sans headings" not in text


def test_public_header_fits_one_row_at_390px(browser: Browser, site: str):
    page = browser.new_page(viewport={"width": 390, "height": 800})
    page.goto(f"{site}/homepage.html")
    header = page.locator("header.sk-public-header")
    assert header.bounding_box()["height"] < 80
    for name in ("Notes", "Source"):
        link = page.locator("header.sk-public-header").get_by_role("link", name=name)
        if link.count():
            assert link.is_visible()
    toggle = page.locator("#theme-toggle")
    assert toggle.is_visible()
    tops = {
        round(el.bounding_box()["y"])
        for el in page.locator("header.sk-public-header a, header.sk-public-header button").all()
        if el.is_visible()
    }
    assert max(tops) - min(tops) < 20
    assert page.evaluate("document.documentElement.scrollWidth <= 390")
    page.close()
