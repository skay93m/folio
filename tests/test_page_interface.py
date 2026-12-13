"""Seams: extension stylesheet loader, page shell interface, and explicit Mermaid trigger."""

from dataclasses import replace

import pytest

import folio
from folio.renderer import ensure_django_setup, render_static

ensure_django_setup()


def test_extension_stylesheet_urls_are_opt_in_by_name():
    from folio.assets import extension_stylesheet_urls

    assert extension_stylesheet_urls("assets") == ()
    assert extension_stylesheet_urls("assets", extensions=("kakeibo",)) == ("assets/css/extensions/kakeibo.css",)
    assert extension_stylesheet_urls("/static/folio/", extensions=("kakeibo",)) == (
        "/static/folio/css/extensions/kakeibo.css",
    )


def test_extension_stylesheet_urls_resolve_through_django_static_by_default():
    from folio.assets import extension_stylesheet_urls

    assert extension_stylesheet_urls(extensions=("kakeibo",)) == ("/static/folio/css/extensions/kakeibo.css",)


def test_unknown_extension_is_rejected_by_the_loader_and_by_contracts():
    from folio.assets import extension_stylesheet_urls

    with pytest.raises(ValueError, match="Unknown Folio extension"):
        extension_stylesheet_urls("assets", extensions=("nope",))
    with pytest.raises(ValueError, match="unknown extension"):
        _launchpad(extensions=("nope",))
    with pytest.raises(ValueError, match="must not repeat"):
        _launchpad(extensions=("kakeibo", "kakeibo"))
    with pytest.raises(TypeError):
        _launchpad(extensions="kakeibo")


def _launchpad(**overrides):
    return folio.Launchpad(
        title="Hello",
        intro="Intro",
        cards=(folio.LaunchpadCard(title="One", description="d", href="/"),),
        **overrides,
    )


def test_pages_load_no_extension_stylesheet_unless_they_name_it():
    assert "css/extensions/" not in render_static(_launchpad())
    page = _launchpad(extensions=("kakeibo",))
    assert "css/extensions/kakeibo.css" in render_static(page)
    assert "css/extensions/kakeibo.css" not in render_static(page, include_extensions=False)


class Bare:
    partial_template = "folio/patterns/launchpad.html"


SHELL_DEFAULTS = {
    "lang": "en-GB",
    "meta_description": "",
    "canonical_url": "",
    "author_meta": "",
    "citation_date": "",
    "include_scripts": True,
    "title": "SK Design System",
    "theme": "light",
    "print_mode": "colour",
    "body_classes": "",
    "show_theme_toggle": True,
    "show_print_selector": False,
    "header_actions": (),
    "home_href": "?page=launchpad",
    "home_aria_label": "SK launchpad",
    "socials": (),
    "socials_aria_label": "Social and academic profiles",
    "footer_copyright": "",
    "footer_note": "",
    "footer_source_url": "",
    "footer_source_label": "open source",
    "is_stage1_shell": False,
    "include_mermaid": False,
    "extensions": (),
    "author": "owner",
}


def test_page_shell_declares_the_renderer_defaults():
    from folio.contracts import PageShell

    shell = PageShell.of(Bare())
    for name, expected in SHELL_DEFAULTS.items():
        assert getattr(shell, name) == expected, name
    assert shell.data_json is None
    assert shell.study_markdown == ""


def test_page_shell_reads_page_values_over_defaults():
    from folio.contracts import PageShell

    class Themed(Bare):
        theme = "dark"
        home_href = "/x"

    shell = PageShell.of(Themed())
    assert (shell.theme, shell.home_href) == ("dark", "/x")


def test_page_shell_requires_partial_template():
    from folio.contracts import PageShell

    with pytest.raises(AttributeError):
        PageShell.of(object())


def test_every_folio_page_type_resolves_a_shell():
    from folio.catalogue import build_catalogue_detail_page, build_catalogue_page
    from folio.contracts import PageShell
    from folio.fixtures import get_pattern_page
    from folio.navigation import PATTERN_KEYS
    from folio.scaffold import ScaffoldPage

    pages = [get_pattern_page(key) for key in PATTERN_KEYS]
    pages += [build_catalogue_page(), build_catalogue_detail_page("mermaid-diagram")]
    pages.append(ScaffoldPage(title="T", body_html="<p>x</p>"))
    for page in pages:
        shell = PageShell.of(page)
        assert shell.partial_template == page.partial_template
        assert shell.theme == page.theme


def test_context_for_a_folio_page_without_optional_fields_uses_shell_defaults():
    from folio.catalogue import build_catalogue_page
    from folio.renderer import _build_context, _resolve_asset_urls

    context = _build_context(build_catalogue_page(), asset_urls=_resolve_asset_urls("assets"))
    assert context["lang"] == "en-GB"
    assert context["socials_aria_label"] == "Social and academic profiles"
    assert context["footer_source_label"] == "open source"
    assert context["show_print_selector"] is False


def test_context_for_a_duck_typed_page_falls_back_to_shell_defaults():
    from folio.renderer import _build_context, _resolve_asset_urls

    context = _build_context(Bare(), asset_urls=_resolve_asset_urls("assets"))
    assert context["page"].__class__ is Bare
    assert context["page_title"] == "SK Design System"
    assert context["home_href"] == "?page=launchpad"
    assert context["has_mermaid"] is False


MERMAID_FENCE = "Intro\n\n```mermaid\nflowchart LR\nA-->B\n```\n"


def _reading(**overrides):
    from folio.fixtures import get_pattern_page

    return replace(get_pattern_page("reading"), **overrides)


@pytest.mark.parametrize(
    ("overrides", "expected"),
    [
        ({"body_html": '<div class="sk-mermaid"><pre class="mermaid">x</pre></div>'}, True),
        ({"body_html": '<pre><code class="language-mermaid">x</code></pre>'}, True),
        ({"body_html": '<p class="notmermaidish">mermaid</p>'}, False),
        ({"body_html": '<p class="plain">x</p>'}, False),
        ({"study_markdown": MERMAID_FENCE}, True),
        ({"study_markdown": "Plain paragraph"}, False),
    ],
)
def test_reading_reports_whether_it_needs_mermaid(overrides, expected):
    assert _reading(**overrides).include_mermaid is expected


def test_scaffold_page_reports_mermaid_from_body_or_any_variant():
    from folio.scaffold import ScaffoldPage, ScaffoldVariant

    diagram = '<div class="mermaid">x</div>'
    assert ScaffoldPage(title="T", body_html=diagram).include_mermaid is True
    assert ScaffoldPage(title="T", body_html="<p>x</p>").include_mermaid is False
    variants = (
        ScaffoldVariant(key="a", label="A", body_html="<p>a</p>"),
        ScaffoldVariant(key="b", label="B", body_html=diagram),
    )
    assert ScaffoldPage(title="T", variants=variants).include_mermaid is True


def test_catalogue_pages_report_mermaid_only_when_the_diagram_entry_is_shown():
    from folio.catalogue import build_catalogue_detail_page, build_catalogue_page

    assert build_catalogue_page().include_mermaid is True
    assert build_catalogue_detail_page("mermaid-diagram").include_mermaid is True
    assert build_catalogue_detail_page("primary-action").include_mermaid is False


def test_renderer_loads_mermaid_from_the_page_trigger():
    from folio.renderer import _build_context, _resolve_asset_urls

    assets = _resolve_asset_urls("assets")
    assert _build_context(_reading(study_markdown=MERMAID_FENCE), asset_urls=assets)["has_mermaid"] is True
    assert _build_context(_reading(), asset_urls=assets)["has_mermaid"] is False


def test_extra_context_still_forces_the_mermaid_decision():
    from folio.renderer import _build_context, _resolve_asset_urls

    assets = _resolve_asset_urls("assets")
    on = _build_context(_reading(), asset_urls=assets, extra_context={"has_mermaid": True})
    off = _build_context(
        _reading(study_markdown=MERMAID_FENCE), asset_urls=assets, extra_context={"has_mermaid": False}
    )
    assert on["has_mermaid"] is True
    assert off["has_mermaid"] is False


def test_include_mermaid_is_authoritative_so_html_alone_never_loads_it():
    from folio.renderer import _build_context, _resolve_asset_urls

    class Downstream(Bare):
        body_html = '<pre class="mermaid">x</pre>'

    class Opted(Bare):
        include_mermaid = True

    class FalseTrigger(Bare):
        include_mermaid = False
        body_html = '<pre class="mermaid">x</pre>'

    assets = _resolve_asset_urls("assets")
    assert _build_context(Downstream(), asset_urls=assets)["has_mermaid"] is False
    assert _build_context(FalseTrigger(), asset_urls=assets)["has_mermaid"] is False
    assert _build_context(Opted(), asset_urls=assets)["has_mermaid"] is True
    assert _build_context(Bare(), asset_urls=assets)["has_mermaid"] is False


def test_scaffold_counts_body_html_alongside_variants_for_mermaid():
    from folio.renderer import _build_context, _resolve_asset_urls
    from folio.scaffold import ScaffoldPage, ScaffoldVariant

    page = ScaffoldPage(
        title="T",
        body_html='<div class="mermaid">x</div>',
        variants=(ScaffoldVariant(key="a", label="A", body_html="<p>plain</p>"),),
    )
    assert page.include_mermaid is True
    assert _build_context(page, asset_urls=_resolve_asset_urls("assets"))["has_mermaid"] is True
    assert "mermaid.min.js" in render_static(page)


def test_rendered_output_loads_mermaid_script_only_when_the_trigger_says_so():
    from folio.scaffold import ScaffoldPage

    assert "mermaid.min.js" in render_static(ScaffoldPage(title="T", body_html='<pre class="mermaid">x</pre>'))
    assert "mermaid.min.js" not in render_static(ScaffoldPage(title="T", body_html="<p>x</p>"))


def test_catalogue_request_is_a_validated_typed_record():
    request = folio.CatalogueRequest(name="Timeline strip", summary="Dated events in a row.", needed_for="Archive page")
    assert request.requested_by == "agent"
    with pytest.raises(ValueError):
        folio.CatalogueRequest(name="Timeline strip", summary=" ", needed_for="x")
    with pytest.raises(ValueError):
        folio.CatalogueRequest(name="Timeline strip", summary="s", needed_for="x", requested_by="robot")
