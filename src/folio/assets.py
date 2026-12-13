"""Shared discovery of Folio extension stylesheets (opt-in per page)."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

_EXTENSIONS_CSS_DIR = Path(__file__).resolve().parent / "static" / "folio" / "css" / "extensions"
_DEFAULT_STATIC_PREFIX = "/static/folio/"


def extension_stylesheet_names() -> tuple[str, ...]:
    """Return the file names of every bundled extension stylesheet, sorted."""
    if not _EXTENSIONS_CSS_DIR.is_dir():
        return ()
    return tuple(sorted(p.name for p in _EXTENSIONS_CSS_DIR.glob("*.css") if p.is_file()))


def extension_stylesheet_urls(
    static_prefix: str | None = None,
    *,
    extensions: Iterable[str] = (),
) -> tuple[str, ...]:
    """Return URLs for the named extension stylesheets, in the order given.

    Extensions are opt-in: ``extensions`` lists names without the ``.css``
    suffix (``("kakeibo",)``) and the default loads none. An unknown name raises
    ``ValueError``. With ``static_prefix`` the URLs are built from that prefix.
    Without it they resolve through Django's ``static()``, falling back to
    ``/static/folio/`` when static files are not configured.
    """
    available = set(extension_stylesheet_names())
    names: list[str] = []
    for extension in extensions:
        file_name = f"{extension}.css"
        if file_name not in available:
            raise ValueError(
                f"Unknown Folio extension {extension!r}; available: {sorted(n.removesuffix('.css') for n in available)}"
            )
        names.append(file_name)
    if static_prefix is None:
        try:
            from django.templatetags.static import static

            return tuple(static(f"folio/css/extensions/{name}") for name in names)
        except Exception:
            static_prefix = _DEFAULT_STATIC_PREFIX
    prefix = static_prefix if static_prefix.endswith("/") else f"{static_prefix}/"
    return tuple(f"{prefix}css/extensions/{name}" for name in names)
