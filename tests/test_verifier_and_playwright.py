"""Slice 5 tests: Static + Playwright verifier, negative fixtures, and all 7 patterns."""

from pathlib import Path

from playwright.sync_api import Page

from folio.bundle import build_release
from folio.verifier import verify_target


def test_playwright_two_doors_dialog_and_study_primitives(page: Page, tmp_path: Path):
    import shutil

    from folio import Dialog, HeaderAction, Launchpad, LaunchpadCard, Reading, render_static
    from folio.bundle import STATIC_SOURCE_DIR
    from folio.verifier import _serve_directory

    site_dir = tmp_path / "site"
    site_dir.mkdir()
    shutil.copytree(STATIC_SOURCE_DIR, site_dir / "assets")

    launchpad = Launchpad(
        title="Choose an activity",
        intro="Focus on one activity.",
        layout="two-door",
        cards=(
            LaunchpadCard("Practice", "Acquire understanding.", "/practice/"),
            LaunchpadCard("Review", "Defend your reasoning.", "/review/"),
        ),
        header_actions=(HeaderAction("Session tools", "session-tools"),),
        dialogs=(Dialog("session-tools", "Session tools", "folio/includes/elements/session_tools.html"),),
    )
    (site_dir / "launchpad.html").write_text(
        render_static(launchpad, static_prefix="assets/"),
        encoding="utf-8",
    )

    study_reading = Reading(
        eyebrow="Lesson",
        title="Recall and defend",
        meta=(),
        study_markdown=(
            "sk: My claim.\n\n"
            "> [!tutor] sonnet 5.5:\n"
            "> Why?\n\n"
            "```quiz\n"
            "id: pw-q1\n"
            'question: "Two plus two?"\n'
            "options:\n"
            '  A: "Three."\n'
            '  B: "Four."\n'
            '  C: "Five."\n'
            '  D: "Six."\n'
            "answer: B\n"
            'explanation: "Two plus two equals four."\n'
            "```\n\n"
            "```mermaid\n"
            "flowchart LR\n"
            "  Read --> Recall\n"
            "  Recall --> Defend\n"
            "```"
        ),
    )
    (site_dir / "reading.html").write_text(
        render_static(study_reading, static_prefix="assets/"),
        encoding="utf-8",
    )

    external_requests: list[str] = []

    def track_request(req):
        if not req.url.startswith(("http://127.0.0.1:", "http://localhost:", "data:", "blob:")):
            external_requests.append(req.url)

    page.on("request", track_request)
    server, base_url = _serve_directory(site_dir)
    try:
        for width in (1280, 390):
            page.set_viewport_size({"width": width, "height": 850})
            page.goto(f"{base_url}/launchpad.html", wait_until="load")
            cards = page.locator(".launch-card")
            first, second = cards.nth(0).bounding_box(), cards.nth(1).bounding_box()
            if width == 1280:
                assert first["y"] == second["y"]
            else:
                assert second["y"] > first["y"]

            trigger = page.get_by_role("button", name="Session tools", exact=True)
            trigger.click()
            assert page.get_by_role("dialog", name="Session tools").is_visible()
            page.get_by_role("button", name="Close Session tools").focus()
            page.keyboard.press("Shift+Tab")
            assert page.get_by_role("dialog").evaluate("el => el.contains(document.activeElement)")
            assert page.get_by_role("link", name="Lessons and reference").evaluate(
                "el => el === document.activeElement"
            )
            page.keyboard.press("Tab")
            assert page.get_by_role("button", name="Close Session tools").evaluate(
                "el => el === document.activeElement"
            )
            page.keyboard.press("Escape")
            assert not page.get_by_role("dialog").is_visible()
            assert trigger.evaluate("el => el === document.activeElement")

            trigger.click()
            page.mouse.click(5, 5)
            assert not page.get_by_role("dialog").is_visible()

            trigger.click()
            page.get_by_role("button", name="Close Session tools").click()
            assert not page.get_by_role("dialog").is_visible()

            page.get_by_role("button", name="Switch to dark theme", exact=True).click()
            assert page.locator("html").get_attribute("data-bs-theme") == "dark"
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        page.set_viewport_size({"width": 1280, "height": 850})
        page.goto(f"{base_url}/reading.html", wait_until="load")
        assert page.locator("[data-quiz-score]").inner_text().strip() == "Score: 0 / 1"
        assert not page.locator(".sk-quiz-explanation").is_visible()
        assert page.get_by_label("Tutor: sonnet 5.5", exact=True).is_visible()

        page.locator('.sk-quiz input[type="radio"][value="A"]').check()
        assert page.locator(".sk-quiz-option").nth(0).evaluate("el => el.classList.contains('is-wrong')")
        assert page.locator(".sk-quiz-option").nth(1).evaluate("el => el.classList.contains('is-correct')")
        assert "Not quite" in page.locator(".sk-quiz-feedback").inner_text()
        assert page.locator(".sk-quiz-explanation").is_visible()
        assert page.locator("[data-quiz-score]").inner_text().strip() == "Score: 0 / 1"

        page.locator('.sk-quiz input[type="radio"][value="B"]').check()
        assert page.locator(".sk-quiz-option").nth(1).evaluate("el => el.classList.contains('is-correct')")
        assert "Correct (B)." in page.locator(".sk-quiz-feedback").inner_text()
        assert page.locator("[data-quiz-score]").inner_text().strip() == "Score: 1 / 1"

        page.locator("[data-quiz-reset]").click()
        assert not page.locator(".sk-quiz-explanation").is_visible()
        assert page.locator("[data-quiz-score]").inner_text().strip() == "Score: 0 / 1"

        mermaid_svg = page.locator(".sk-mermaid .mermaid svg")
        mermaid_svg.wait_for(state="visible", timeout=10000)
        assert page.locator(".sk-mermaid .mermaid").get_attribute("data-mermaid-theme") == "neutral"
        light_svg_html = page.locator(".sk-mermaid .mermaid").inner_html()

        page.get_by_role("button", name="Switch to dark theme", exact=True).click()
        assert page.locator("html").get_attribute("data-bs-theme") == "dark"
        page.wait_for_function(
            "() => document.querySelector('.sk-mermaid .mermaid')?.getAttribute('data-mermaid-theme') === 'dark' && document.querySelector('.sk-mermaid .mermaid svg') !== null"
        )
        dark_svg_html = page.locator(".sk-mermaid .mermaid").inner_html()
        assert dark_svg_html != light_svg_html

        page.locator('.sk-quiz input[type="radio"][value="B"]').check()
        page.emulate_media(media="print")
        print_filter = page.locator(".sk-mermaid .mermaid svg").evaluate("el => getComputedStyle(el).filter")
        assert "invert(1)" in print_filter
        assert page.locator(".sk-quiz-feedback").is_visible()
        assert not page.locator("[data-quiz-reset]").is_visible()
        assert (
            page.locator(".sk-quiz-option.is-correct").evaluate("el => getComputedStyle(el).backgroundColor")
            == "rgb(216, 243, 236)"
        )
        page.evaluate("() => { document.documentElement.dataset.printMode = 'greyscale'; }")
        assert (
            page.locator(".sk-quiz-option.is-correct").evaluate("el => getComputedStyle(el).backgroundColor")
            == "rgb(238, 238, 238)"
        )
        page.evaluate("() => { document.documentElement.dataset.printMode = 'colour'; }")
        page.emulate_media(media="screen")

        page.set_viewport_size({"width": 390, "height": 850})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert external_requests == []
    finally:
        page.remove_listener("request", track_request)
        server.shutdown()
        server.server_close()


def test_playwright_scriptless_markdown_consumer(page: Page):
    from dataclasses import replace

    from folio import HomepageNoteItem, Reading, render_static
    from folio.fixtures import build_homepage

    reading = Reading(
        eyebrow="Note",
        title="A clean article title",
        meta=(),
        body_html='<p>Markdown prose with <a href="/source/">a source</a>.</p>',
        include_scripts=False,
        author_meta="Sample Author",
        citation_date="2026-11-23",
        meta_description="A short note",
        canonical_url="https://example.com/note/",
    )
    page.set_content(render_static(reading, extra_context={"page_title": "Note · Site"}))
    assert page.locator(".sk-reading-body a").inner_text() == "a source"
    assert page.locator(".abstract").count() == 0
    assert page.locator(".reading-toc .eyebrow").count() == 0
    assert page.locator("script").count() == 0
    assert page.locator("html").get_attribute("lang") == "en-GB"
    assert page.locator('meta[name="citation_title"]').get_attribute("content") == "A clean article title"
    assert page.locator('meta[name="description"]').get_attribute("content") == "A short note"
    assert page.locator('link[rel="canonical"]').get_attribute("href") == "https://example.com/note/"

    homepage = replace(
        build_homepage(),
        include_scripts=False,
        long_form_notes=(HomepageNoteItem("essay", "A longer essay", "23 November 2026", "Summary.", "/essay/"),),
    )
    page.set_content(render_static(homepage))
    assert page.locator('.sk-link-card[href="/essay/"] .sk-link-card-title').inner_text() == "A longer essay"
    assert page.locator('.sk-link-card[href="/essay/"] .sk-link-card-kind').inner_text() == "Note"
    assert page.locator("script").count() == 0


def test_verifier_rejects_negative_static_and_overflow_fixtures(tmp_path: Path):
    # 1. JS template-literal backtick
    bad_js = tmp_path / "bad-js.html"
    bad_js.write_text(
        '<!doctype html><html lang="en" data-bs-theme="light"><body>'
        "<main><p>Hello</p></main>"
        "<script>const x = `template ${1}`;</script>"
        "</body></html>",
        encoding="utf-8",
    )
    res_js = verify_target(bad_js, run_playwright=False, check_catalogue=False)
    assert not res_js.passed
    assert any("backtick" in err.lower() for err in res_js.errors)

    # 2. Faux <em> in Serif reading prose
    bad_serif = tmp_path / "bad-serif.html"
    bad_serif.write_text(
        '<!doctype html><html lang="en" data-bs-theme="light"><body>'
        '<article class="article"><p>This has <em>faux italic</em> text.</p></article>'
        "</body></html>",
        encoding="utf-8",
    )
    res_serif = verify_target(bad_serif, run_playwright=False, check_catalogue=False)
    assert not res_serif.passed
    assert any("faux" in err.lower() for err in res_serif.errors)

    # 3. Unapproved inline <style> token override
    bad_style = tmp_path / "bad-style.html"
    bad_style.write_text(
        '<!doctype html><html lang="en" data-bs-theme="light"><head>'
        "<style>:root { --sk-paper: #ff00ff; }</style>"
        "</head><body><main><p>Bad style</p></main></body></html>",
        encoding="utf-8",
    )
    res_style = verify_target(bad_style, run_playwright=False, check_catalogue=False)
    assert not res_style.passed
    assert any("inline <style>" in err.lower() for err in res_style.errors)

    # 4. Horizontal overflow caught by Playwright
    bad_overflow = tmp_path / "bad-overflow.html"
    bad_overflow.write_text(
        '<!doctype html><html lang="en" data-bs-theme="light"><body style="margin:0">'
        '<div style="width:2200px;height:20px;">wide</div>'
        "</body></html>",
        encoding="utf-8",
    )
    res_overflow = verify_target(bad_overflow, run_playwright=True, check_catalogue=False)
    assert not res_overflow.passed
    assert any("overflow" in err.lower() for err in res_overflow.errors)

    # 5. External directory .js file containing template-literal backtick
    ext_dir = tmp_path / "ext-site"
    ext_dir.mkdir()
    (ext_dir / "app.js").write_text("const greeting = `hello ${name}`;\n", encoding="utf-8")
    (ext_dir / "index.html").write_text(
        '<!doctype html><html lang="en"><body><script src="app.js"></script></body></html>',
        encoding="utf-8",
    )
    res_ext_js = verify_target(ext_dir, run_playwright=False, check_catalogue=False)
    assert not res_ext_js.passed
    assert any("backtick" in err.lower() for err in res_ext_js.errors)

    # 6. Low-contrast status badge caught by WCAG 2.2 AA check
    bad_contrast = tmp_path / "bad-contrast.html"
    bad_contrast.write_text(
        '<!doctype html><html lang="en" data-bs-theme="light"><head>'
        "<style>"
        ":root { --sk-paper: #f7f6f2; }"
        "body { background: #f7f6f2; color: #34344a; font-family: 'IBM Plex Sans', sans-serif; }"
        ".status-success { background: #d8f3ec; color: #90d8c8; padding: 4px 8px; display: inline-block; }"
        "</style></head><body>"
        '<a href="#main">Skip</a><button type="button">Action</button>'
        '<span class="status-success">Low contrast</span>'
        "</body></html>",
        encoding="utf-8",
    )
    res_contrast = verify_target(bad_contrast, run_playwright=True, check_catalogue=False)
    assert not res_contrast.passed
    assert any("wcag aa contrast" in err.lower() for err in res_contrast.errors)

    # 7. SK page without focusable visible interactive control caught by keyboard check
    bad_focus = tmp_path / "bad-focus.html"
    bad_focus.write_text(
        '<!doctype html><html lang="en" data-bs-theme="light"><head>'
        "<style>"
        ":root { --sk-paper: #f7f6f2; }"
        "body { background: #f7f6f2; color: #34344a; font-family: 'IBM Plex Sans', sans-serif; }"
        "</style></head><body><main><p>No controls here</p></main></body></html>",
        encoding="utf-8",
    )
    res_focus = verify_target(bad_focus, run_playwright=True, check_catalogue=False)
    assert not res_focus.passed
    assert any("body/document" in err.lower() or "interactive control" in err.lower() for err in res_focus.errors)

    # 8. file:// asset link caught statically
    bad_file_url = tmp_path / "bad-file-url.html"
    bad_file_url.write_text(
        '<!doctype html><html lang="en" data-bs-theme="light"><head>'
        '<link rel="stylesheet" href="file:///tmp/sk-design-system.css" />'
        '<script src="file:///tmp/folio.js"></script>'
        "</head><body><main><p>File links</p></main></body></html>",
        encoding="utf-8",
    )
    res_file_url = verify_target(bad_file_url, run_playwright=False, check_catalogue=False)
    assert not res_file_url.passed
    assert any("file://" in err.lower() for err in res_file_url.errors)

    # 9. Zero loaded stylesheets (stylesheetCount == 0) caught by Playwright
    no_styles = tmp_path / "no-styles.html"
    no_styles.write_text(
        '<!doctype html><html lang="en" data-bs-theme="light"><body><main><p>Unstyled page</p></main></body></html>',
        encoding="utf-8",
    )
    res_no_styles = verify_target(no_styles, run_playwright=True, check_catalogue=False)
    assert not res_no_styles.passed
    assert any("stylesheetcount == 0" in err.lower() for err in res_no_styles.errors)

    # 10. Failed asset request (404 CSS/JS) caught by Playwright even when another stylesheet exists
    broken_asset_dir = tmp_path / "broken-assets"
    broken_asset_dir.mkdir()
    (broken_asset_dir / "index.html").write_text(
        '<!doctype html><html lang="en" data-bs-theme="light"><head>'
        "<style>body { margin: 0; }</style>"
        '<link rel="stylesheet" href="missing.css" />'
        '<script src="missing.js"></script>'
        "</head><body><main><p>Broken assets</p></main></body></html>",
        encoding="utf-8",
    )
    res_broken_asset = verify_target(broken_asset_dir, run_playwright=True, check_catalogue=False)
    assert not res_broken_asset.passed
    assert any("missing.css" in err for err in res_broken_asset.errors)
    assert any("missing.js" in err for err in res_broken_asset.errors)

    # 11. External network request caught by offline Playwright check
    external_dir = tmp_path / "external-cdn"
    external_dir.mkdir()
    (external_dir / "index.html").write_text(
        '<!doctype html><html lang="en" data-bs-theme="light"><head>'
        "<style>body { margin: 0; }</style>"
        '<script src="https://cdn.example.invalid/mermaid.min.js"></script>'
        "</head><body><main><p>External script</p></main></body></html>",
        encoding="utf-8",
    )
    res_external = verify_target(external_dir, run_playwright=True, check_catalogue=False)
    assert not res_external.passed
    assert any("external" in err.lower() and "cdn.example.invalid" in err for err in res_external.errors)

    # 12. Unrendered .mermaid block without SVG caught by Playwright check
    unrendered_mermaid = tmp_path / "unrendered-mermaid"
    unrendered_mermaid.mkdir()
    (unrendered_mermaid / "index.html").write_text(
        '<!doctype html><html lang="en" data-bs-theme="light"><head>'
        "<style>body { margin: 0; }</style>"
        '</head><body><main><figure class="sk-mermaid"><pre class="mermaid">flowchart LR\nA-->B</pre></figure></main></body></html>',
        encoding="utf-8",
    )
    res_unrendered = verify_target(unrendered_mermaid, run_playwright=True, check_catalogue=False)
    assert not res_unrendered.passed
    assert any("mermaid" in err.lower() and "svg" in err.lower() for err in res_unrendered.errors)

    # 13. Un-upgraded pre > code.language-mermaid without SVG caught by Playwright check
    unupgraded_code_mermaid = tmp_path / "unupgraded-mermaid"
    unupgraded_code_mermaid.mkdir()
    (unupgraded_code_mermaid / "index.html").write_text(
        '<!doctype html><html lang="en" data-bs-theme="light"><head>'
        "<style>body { margin: 0; }</style>"
        '</head><body><main><pre><code class="language-mermaid">flowchart LR\nA-->B</code></pre></main></body></html>',
        encoding="utf-8",
    )
    res_unupgraded = verify_target(unupgraded_code_mermaid, run_playwright=True, check_catalogue=False)
    assert not res_unupgraded.passed
    assert any("mermaid" in err.lower() and "svg" in err.lower() for err in res_unupgraded.errors)


def test_verifier_enforces_no_inline_style_elements_with_escape_hatch_and_allows_json_scripts(tmp_path: Path):
    plain_inline_style = tmp_path / "plain-inline-style.html"
    plain_inline_style.write_text(
        '<!doctype html><html lang="en" data-bs-theme="light"><head>'
        "<style>body { margin: 0; }</style>"
        "</head><body><main><p>Plain inline style</p></main></body></html>",
        encoding="utf-8",
    )
    res_blocked = verify_target(plain_inline_style, run_playwright=False, check_catalogue=False)
    assert not res_blocked.passed
    assert any(
        "no-inline-style-elements" in err.lower() and "inline <style>" in err.lower() for err in res_blocked.errors
    )

    res_allowed = verify_target(
        plain_inline_style,
        run_playwright=False,
        check_catalogue=False,
        allow_inline_style=True,
    )
    assert res_allowed.passed, f"Expected allow_inline_style=True to pass, got {res_allowed.errors}"

    # Token override inside <style> still fails even when allow_inline_style=True
    override_style = tmp_path / "override-inline-style.html"
    override_style.write_text(
        '<!doctype html><html lang="en" data-bs-theme="light"><head>'
        "<style>:root { --sk-paper: #ff00ff; }</style>"
        "</head><body><main><p>Override</p></main></body></html>",
        encoding="utf-8",
    )
    res_override = verify_target(
        override_style,
        run_playwright=False,
        check_catalogue=False,
        allow_inline_style=True,
    )
    assert not res_override.passed
    assert any("token override" in err.lower() for err in res_override.errors)

    # JSON payload script tag is data, not executable JS
    json_payload_doc = tmp_path / "json-data.html"
    json_payload_doc.write_text(
        '<!doctype html><html lang="en" data-bs-theme="light"><body>'
        "<main><p>Data separated</p></main>"
        '<script id="page-data" type="application/json">{"note":"backtick ` ok in json"}</script>'
        "</body></html>",
        encoding="utf-8",
    )
    res_json = verify_target(json_payload_doc, run_playwright=False, check_catalogue=False)
    assert res_json.passed, f"Expected JSON script payload to pass, got {res_json.errors}"


def test_verifier_enforces_no_unresolved_custom_classes_in_playwright(tmp_path: Path):
    bad_classes_html = tmp_path / "unresolved-classes.html"
    bad_classes_html.write_text(
        '<!doctype html><html lang="en-GB" data-bs-theme="light"><head>'
        '<link rel="stylesheet" href="assets/vendor/bootstrap.min.css" />'
        '<link rel="stylesheet" href="assets/css/sk-design-system.css" />'
        "</head><body>"
        '<main id="main" class="page-shell">'
        '<h1 class="mt-0">Custom class check</h1>'
        '<div class="kakeibo-unmapped-widget zen-missing-card journal-ghost-note sk-phantom-box">Test</div>'
        '<button type="button" class="btn btn-primary">Save</button>'
        "</main>"
        '<script src="assets/vendor/bootstrap.bundle.min.js"></script>'
        '<script src="assets/js/folio.js"></script>'
        "</body></html>",
        encoding="utf-8",
    )
    res_fail = verify_target(bad_classes_html, run_playwright=True, check_catalogue=False)
    assert not res_fail.passed
    joined = "\n".join(res_fail.errors)
    assert "no-unresolved-custom-classes" in joined
    for cls_name in ("kakeibo-unmapped-widget", "zen-missing-card", "journal-ghost-note", "sk-phantom-box"):
        assert cls_name in joined

    good_ext_html = tmp_path / "resolved-extension-classes.html"
    good_ext_html.write_text(
        '<!doctype html><html lang="en-GB" data-bs-theme="light"><head>'
        '<link rel="stylesheet" href="assets/vendor/bootstrap.min.css" />'
        '<link rel="stylesheet" href="assets/css/sk-design-system.css" />'
        '<link rel="stylesheet" href="assets/css/extensions/kakeibo.css" />'
        "</head><body>"
        '<main id="main" class="page-shell">'
        '<h1 class="mt-0">Extension classes</h1>'
        '<div class="sk-balance-sheet"><details class="sk-disclosure"><summary>Summary</summary></details></div>'
        '<button type="button" class="btn btn-primary">Save</button>'
        "</main>"
        '<script src="assets/vendor/bootstrap.bundle.min.js"></script>'
        '<script src="assets/js/folio.js"></script>'
        "</body></html>",
        encoding="utf-8",
    )
    res_pass = verify_target(good_ext_html, run_playwright=True, check_catalogue=False)
    assert res_pass.passed, f"Expected resolved extension classes to pass, got {res_pass.errors}"


def test_verifier_passes_on_built_dist_and_live_server(tmp_path: Path, live_server):
    dist_dir = tmp_path / "dist"
    build_release(dist_dir, version="v0.1.0", git_sha="testsha")

    dist_result = verify_target(dist_dir, run_playwright=True)
    assert dist_result.passed, f"dist verification failed: {dist_result.errors}"

    live_result = verify_target(live_server.url, run_playwright=True)
    assert live_result.passed, f"live_server verification failed: {live_result.errors}"


def test_playwright_all_seven_patterns_interactions_and_print(page: Page, live_server):
    # 1. Launchpad Light & D1 Dark + 390px + keyboard focus
    page.set_viewport_size({"width": 1280, "height": 800})
    page.goto(f"{live_server.url}/?page=launchpad")
    page.wait_for_function("() => document.fonts.ready")
    assert page.evaluate("() => getComputedStyle(document.body).backgroundColor") == "rgb(247, 246, 242)"
    page.click("#theme-toggle")
    assert page.evaluate("() => document.documentElement.dataset.bsTheme") == "dark"
    assert page.evaluate("() => getComputedStyle(document.body).backgroundColor") == "rgb(23, 25, 28)"

    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")

    # 2. Homepage Stage 1 static footer + F3 Serif
    page.set_viewport_size({"width": 1280, "height": 800})
    page.goto(f"{live_server.url}/?page=homepage")
    assert page.locator(".prototype-controls").count() == 0
    assert page.evaluate("() => getComputedStyle(document.querySelector('.sk-site-footer')).position") == "static"
    assert "IBM Plex Sans" in page.evaluate(
        "() => getComputedStyle(document.querySelector('.sk-band-body p')).fontFamily"
    )
    assert "IBM Plex Serif" in page.evaluate("() => getComputedStyle(document.querySelector('h2')).fontFamily")
    assert "IBM Plex Mono" in page.evaluate("() => getComputedStyle(document.querySelector('.sk-eyebrow')).fontFamily")

    # 3. Reading pattern + print modes
    page.goto(f"{live_server.url}/?page=reading")
    assert "IBM Plex Serif" in page.evaluate("() => getComputedStyle(document.querySelector('.article p')).fontFamily")
    for mode in ("colour", "greyscale", "black-white"):
        page.evaluate(f"() => {{ document.documentElement.dataset.printMode = '{mode}'; }}")
        page.emulate_media(media="print")
        assert page.evaluate("() => getComputedStyle(document.body).backgroundColor") == "rgb(255, 255, 255)"
        assert page.evaluate("() => getComputedStyle(document.querySelector('.site-header')).display") == "none"
    page.emulate_media(media="screen")

    # 4. Dashboard period switch
    page.goto(f"{live_server.url}/?page=dashboard")
    assert "28" in page.locator("#metrics").inner_text()
    page.select_option("#period", "month")
    assert "92" in page.locator("#metrics").inner_text()

    # 5. SearchIndex filter and empty state
    page.goto(f"{live_server.url}/?page=search")
    page.fill("#search-text", "housekeeping")
    page.click("#run-search")
    assert "1 notes" in page.locator("#result-count").inner_text()
    page.click('[data-search-mode="Observations"]')
    assert page.locator("#search-empty").is_visible()

    # 6. Work with journal preview
    page.goto(f"{live_server.url}/?page=work")
    page.click("#switch-scope")
    assert "[general]" in page.locator("#scope-label").inner_text()
    page.fill("#journal-text", "Captured insight in memory-only preview.")
    page.click("#journal-add")
    assert page.locator("#all-count").inner_text() == "2"

    # 7. Work queues arrival, completion, and consistent #ticket-code
    page.goto(f"{live_server.url}/?page=queue")
    initial_count = int(page.locator('.queue-tab[data-queue="housekeeping"] .count-pill').inner_text())
    page.locator(".ticket-link").first.click()
    assert "Daily housekeeping" in page.locator("#ticket-code").inner_text()
    page.click("#ticket-close")
    page.click("#simulate-arrival")
    assert int(page.locator('.queue-tab[data-queue="housekeeping"] .count-pill').inner_text()) == initial_count + 1
    page.locator(".ticket-link").last.click()
    assert "Daily housekeeping" in page.locator("#ticket-code").inner_text()
    page.click("#ticket-close")
    page.locator(".ticket-link").first.click()
    page.click("#ticket-complete")
    assert int(page.locator('.queue-tab[data-queue="housekeeping"] .count-pill').inner_text()) == initial_count

    # 8. Catalogue + primary-action focus ring, coral contrast, Light/Dark, 390px
    page.goto(f"{live_server.url}/catalogue/primary-action/")
    btn = page.locator(".catalogue-preview .btn-primary")
    assert btn.evaluate("el => getComputedStyle(el).backgroundColor") == "rgb(255, 79, 64)"
    assert btn.evaluate("el => getComputedStyle(el).color") == "rgb(39, 27, 36)"
    page.locator(".breadcrumb a").last.focus()
    page.keyboard.press("Tab")
    assert btn.evaluate("el => document.activeElement === el")
    assert btn.evaluate("el => getComputedStyle(el).outlineStyle") != "none"
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")


def test_playwright_homepage_d1_dark_theme_and_search_initial_filter(page: Page, live_server, tmp_path: Path):
    # 1. Homepage rendered in D1 Dark (?page=homepage&theme=dark)
    page.set_viewport_size({"width": 1280, "height": 800})
    page.goto(f"{live_server.url}/?page=homepage&theme=dark")
    page.wait_for_function("() => document.fonts.ready")
    assert page.evaluate("() => document.documentElement.dataset.bsTheme") == "dark"
    assert page.evaluate("() => getComputedStyle(document.body).backgroundColor") == "rgb(23, 25, 28)"
    assert page.evaluate("() => getComputedStyle(document.body).color") == "rgb(238, 240, 242)"

    contrasts = page.evaluate(
        """() => {
            function parseColor(str) {
                const m = str && str.match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)/);
                return m ? [Number(m[1]), Number(m[2]), Number(m[3])] : null;
            }
            function lum(rgb) {
                const c = rgb.map(v => {
                    const s = v / 255;
                    return s <= 0.04045 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
                });
                return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
            }
            function ratio(fgStr, bgStr) {
                const l1 = lum(parseColor(fgStr));
                const l2 = lum(parseColor(bgStr));
                return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
            }
            const bg = getComputedStyle(document.body).backgroundColor;
            return {
                body: ratio(getComputedStyle(document.body).color, bg),
                heading: ratio(getComputedStyle(document.querySelector('h2')).color, bg),
                muted: ratio(getComputedStyle(document.querySelector('.sk-eyebrow')).color, bg),
                link: ratio(getComputedStyle(document.querySelector('.sk-index-title')).color, bg),
            };
        }"""
    )
    for role, val in contrasts.items():
        assert val >= 4.5, f"D1 Dark Homepage {role} contrast {val:.2f} < 4.5"

    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("() => document.documentElement.scrollWidth <= window.innerWidth")

    # 2. SearchIndex with initial query & active_filters invokes runSearchFilter() on load
    import shutil

    from folio import render_static
    from folio.bundle import STATIC_SOURCE_DIR
    from folio.contracts import SearchFilter, SearchIndex
    from folio.fixtures import build_search

    base_search = build_search()
    prefilled = SearchIndex(
        eyebrow=base_search.eyebrow,
        title=base_search.title,
        intro=base_search.intro,
        facets=base_search.facets,
        modes=base_search.modes,
        selected_mode="Notes",
        records=base_search.records,
        active_filters=(SearchFilter("topic", "equals", "Housekeeping"),),
        query="queue",
    )
    search_dir = tmp_path / "search-init"
    search_dir.mkdir()
    shutil.copytree(STATIC_SOURCE_DIR, search_dir / "assets")
    (search_dir / "index.html").write_text(
        render_static(prefilled, static_prefix="assets/"),
        encoding="utf-8",
    )
    obs_mode = SearchIndex(
        eyebrow=base_search.eyebrow,
        title=base_search.title,
        intro=base_search.intro,
        facets=base_search.facets,
        modes=base_search.modes,
        selected_mode="Observations",
        records=base_search.records,
    )
    (search_dir / "obs.html").write_text(
        render_static(obs_mode, static_prefix="assets/"),
        encoding="utf-8",
    )
    from folio.verifier import _serve_directory

    server, base_url = _serve_directory(search_dir)
    try:
        page.set_viewport_size({"width": 1280, "height": 800})
        page.goto(f"{base_url}/index.html")
        assert "1 notes in this sample" in page.locator("#result-count").inner_text()
        page.goto(f"{base_url}/obs.html")
        assert "0 observations in this sample" in page.locator("#result-count").inner_text()
        assert page.locator("#search-empty").is_visible()
    finally:
        server.shutdown()
        server.server_close()
