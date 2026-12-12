"""Dual rendering adapters for Django HTTP/HTMX and standalone static HTML."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

import django
from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.template.loader import render_to_string

from folio.assets import extension_stylesheet_urls
from folio.contracts import MERMAID_ENTRY_ID, PageShell, html_has_mermaid


def ensure_django_setup() -> None:
    """Configure minimal in-memory Django settings when Folio is used standalone."""
    if settings.configured:
        return
    settings.configure(
        DEBUG=False,
        SECRET_KEY="folio-standalone-renderer",
        INSTALLED_APPS=["folio"],
        TEMPLATES=[
            {
                "BACKEND": "django.template.backends.django.DjangoTemplates",
                "DIRS": [],
                "APP_DIRS": True,
                "OPTIONS": {
                    "context_processors": [],
                },
            }
        ],
        DATABASES={
            "default": {
                "ENGINE": "django.db.backends.sqlite3",
                "NAME": ":memory:",
            }
        },
        STATIC_URL="/static/",
        USE_TZ=True,
    )
    django.setup()


def _resolve_asset_urls(
    static_prefix: str | None = None,
    *,
    include_extensions: bool = True,
) -> dict[str, Any]:
    extension_css = extension_stylesheet_urls(static_prefix) if include_extensions else ()
    if static_prefix is None:
        try:
            from django.templatetags.static import static

            return {
                "bootstrap_css": static("folio/vendor/bootstrap.min.css"),
                "sk_css": static("folio/css/sk-design-system.css"),
                "extension_css": extension_css,
                "bootstrap_js": static("folio/vendor/bootstrap.bundle.min.js"),
                "mermaid_js": static("folio/vendor/mermaid.min.js"),
                "folio_js": static("folio/js/folio.js"),
            }
        except Exception:
            prefix = "/static/folio/"
    else:
        prefix = static_prefix if static_prefix.endswith("/") else f"{static_prefix}/"

    return {
        "bootstrap_css": f"{prefix}vendor/bootstrap.min.css",
        "sk_css": f"{prefix}css/sk-design-system.css",
        "extension_css": extension_css,
        "bootstrap_js": f"{prefix}vendor/bootstrap.bundle.min.js",
        "mermaid_js": f"{prefix}vendor/mermaid.min.js",
        "folio_js": f"{prefix}js/folio.js",
    }


def _legacy_mermaid_scan(page: Any, study_blocks: Any) -> bool:
    """Scan page content for Mermaid when the explicit ``include_mermaid`` trigger is false or absent.

    Downstream dataclasses outside Folio never declare the trigger, and a page may
    declare it ``False`` while still carrying a diagram in ``body_html``; both rely on this scan.
    """
    if any(getattr(block, "kind", "") == "mermaid" for block in study_blocks):
        return True
    if html_has_mermaid(getattr(page, "body_html", "")):
        return True
    if any(html_has_mermaid(getattr(v, "body_html", "")) for v in getattr(page, "variants", None) or ()):
        return True
    rendered_entry = getattr(page, "rendered_entry", None)
    if rendered_entry is not None and getattr(rendered_entry.entry, "id", "") == MERMAID_ENTRY_ID:
        return True
    return any(
        getattr(item.entry, "id", "") == MERMAID_ENTRY_ID
        for group in getattr(page, "groups", None) or ()
        for item in getattr(group, "entries", ())
    )


def _page_has_mermaid(
    page: Any,
    shell: PageShell,
    context: dict[str, Any],
    extra_context: dict[str, Any] | None,
) -> bool:
    """Decide whether to load Mermaid: caller override, then the page trigger, then the legacy scan.

    The trigger is additive: ``include_mermaid = False`` never suppresses the scan, matching the
    behaviour before ``PageShell``. Making the trigger authoritative is a follow-up (ADR 0020 amendment).
    """
    if extra_context and "has_mermaid" in extra_context:
        return bool(extra_context["has_mermaid"])
    if shell.include_mermaid:
        return True
    return _legacy_mermaid_scan(page, context.get("study_blocks", ()))


def _build_context(
    page: Any,
    *,
    asset_urls: dict[str, Any],
    extra_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    shell = PageShell.of(page)
    context: dict[str, Any] = {
        "page": page,
        "lang": shell.lang,
        "meta_description": shell.meta_description,
        "canonical_url": shell.canonical_url,
        "author_meta": shell.author_meta,
        "citation_date": shell.citation_date,
        "include_scripts": shell.include_scripts,
        "page_title": shell.title,
        "theme": shell.theme,
        "print_mode": shell.print_mode,
        "partial_template": shell.partial_template,
        "body_classes": shell.body_classes,
        "asset_urls": asset_urls,
        "show_theme_toggle": shell.show_theme_toggle,
        "show_print_selector": shell.show_print_selector,
        "header_actions": shell.header_actions,
        "home_href": shell.home_href,
        "home_aria_label": shell.home_aria_label,
        "socials": shell.socials,
        "socials_aria_label": shell.socials_aria_label,
        "footer_copyright": shell.footer_copyright,
        "footer_note": shell.footer_note,
        "footer_source_url": shell.footer_source_url,
        "footer_source_label": shell.footer_source_label,
        "is_stage1_shell": shell.is_stage1_shell,
    }
    if shell.data_json is not None:
        context["page_json_data"] = page.data_json
    elif hasattr(page, "to_json_data"):
        context["page_json_data"] = page.to_json_data()
    elif hasattr(page, "periods"):
        context["page_json_data"] = {p.period_key: asdict(p) for p in page.periods}
    if shell.study_markdown:
        from folio.study import parse_study_markup

        study_blocks = parse_study_markup(shell.study_markdown)
        context["study_blocks"] = study_blocks
        context["quiz_count"] = sum(1 for block in study_blocks if block.kind == "quiz")
    if extra_context:
        context.update(extra_context)
    context["has_mermaid"] = _page_has_mermaid(page, shell, context, extra_context)
    return context


def render(
    request: HttpRequest,
    page: Any,
    *,
    status: int = 200,
    partial: bool | None = None,
    extra_context: dict[str, Any] | None = None,
) -> HttpResponse:
    """Render a typed Folio page or HTMX partial into a Django HttpResponse."""
    ensure_django_setup()
    is_partial = partial if partial is not None else request.headers.get("HX-Request", "").lower() == "true"
    template_name = page.partial_template if is_partial else "folio/base.html"
    context = _build_context(
        page,
        asset_urls=_resolve_asset_urls(None),
        extra_context=extra_context,
    )
    html = render_to_string(template_name, context, request=request)
    return HttpResponse(html, status=status)


def render_static(
    page: Any,
    *,
    static_prefix: str = "/static/folio/",
    asset_urls: dict[str, Any] | None = None,
    extra_context: dict[str, Any] | None = None,
    include_extensions: bool = True,
) -> str:
    """Render a complete standalone HTML string for a typed Folio page."""
    ensure_django_setup()
    resolved_assets = asset_urls or _resolve_asset_urls(
        static_prefix,
        include_extensions=include_extensions,
    )
    context = _build_context(
        page,
        asset_urls=resolved_assets,
        extra_context=extra_context,
    )
    return render_to_string("folio/base.html", context)
