"""Slice 4 tests: Deterministic release bundler and atomic staging."""

import json
from pathlib import Path

import pytest

from folio.bundle import BuildManifest, build_release


def test_build_release_writes_deterministic_manifest_and_assets(tmp_path: Path):
    out1 = tmp_path / "dist-a"
    out2 = tmp_path / "dist-b"

    m1 = build_release(out1, version="v0.1.0", git_sha="abc1234")
    build_release(out2, version="v0.1.0", git_sha="abc1234")

    assert isinstance(m1, BuildManifest)
    manifest1 = json.loads((out1 / "manifest.json").read_text(encoding="utf-8"))
    manifest2 = json.loads((out2 / "manifest.json").read_text(encoding="utf-8"))

    assert manifest1 == manifest2
    assert manifest1["version"] == "v0.1.0"
    assert manifest1["git_sha"] == "abc1234"
    assert manifest1["bootstrap_version"] == "5.3.9"
    assert manifest1["load_order"] == [
        "assets/vendor/bootstrap.min.css",
        "assets/css/sk-design-system.css",
        "assets/vendor/bootstrap.bundle.min.js",
        "assets/js/folio.js",
    ]
    assert "assets/vendor/BOOTSTRAP-LICENSE" in manifest1["licences"]
    assert "assets/vendor/MERMAID-LICENSE" in manifest1["licences"]
    assert "assets/fonts/IBMPlexSans.ttf" in manifest1["fonts"]

    for rel_path in (
        "index.html",
        "homepage.html",
        "reading.html",
        "dashboard.html",
        "search.html",
        "work.html",
        "queue.html",
        "elements.html",
        "catalogue.html",
        "catalogue/primary-action.html",
        "class-index.json",
        "assets/css/sk-design-system.css",
        "assets/js/folio.js",
        "assets/vendor/mermaid.min.js",
        "assets/vendor/MERMAID-LICENSE",
        "assets/approved-palette.json",
    ):
        assert (out1 / rel_path).is_file(), f"Missing {rel_path}"
        assert rel_path in manifest1["assets"]
        assert (out1 / rel_path).read_bytes() == (out2 / rel_path).read_bytes()

    homepage_html = (out1 / "homepage.html").read_text(encoding="utf-8")
    assert 'href="assets/css/sk-design-system.css"' in homepage_html
    assert 'href="/static/' not in homepage_html

    for cat_file in ("catalogue.html", "elements.html"):
        cat_html = (out1 / cat_file).read_text(encoding="utf-8")
        assert 'class="sk-logo" href="index.html"' in cat_html
        assert "/?page=launchpad" not in cat_html

    detail_html = (out1 / "catalogue/primary-action.html").read_text(encoding="utf-8")
    assert 'class="sk-logo" href="../index.html"' in detail_html
    assert 'href="../search.html"' in detail_html
    assert 'href="../work.html"' in detail_html
    assert 'href="../queue.html"' in detail_html
    assert "/?page=" not in detail_html

    reading_html = (out1 / "reading.html").read_text(encoding="utf-8")
    assert 'id="" class="article-footnote"' not in reading_html
    assert 'id="footnote-1" class="article-footnote"' in reading_html

    class_index = json.loads((out1 / "class-index.json").read_text(encoding="utf-8"))
    assert class_index["version"] == "v0.1.0"
    assert "sk-logo" in class_index["classes"]
    assert "--sk-paper" in class_index["tokens"]["sk"]
    assert "page-shell" in class_index["layout_primitives"]


def test_build_release_bundles_core_css_only_and_ships_extensions_separately(tmp_path: Path):
    from folio.bundle import STATIC_SOURCE_DIR

    ext_css = STATIC_SOURCE_DIR / "css" / "extensions" / "kakeibo.css"
    assert ext_css.is_file()
    ext_text = ext_css.read_text(encoding="utf-8")
    for selector in (
        ".kakeibo-shell",
        ".zen-desk-frame",
        ".sk-journal-rail",
        ".sk-balance-sheet",
        ".sk-row-popover",
        ".sk-disclosure",
    ):
        assert selector in ext_text

    out1 = tmp_path / "dist-ext-a"
    out2 = tmp_path / "dist-ext-b"
    build_release(out1, version="v0.2.0", git_sha="extsha1")
    build_release(out2, version="v0.2.0", git_sha="extsha1")

    bundled_css_1 = (out1 / "assets" / "css" / "sk-design-system.css").read_text(encoding="utf-8")
    bundled_css_2 = (out2 / "assets" / "css" / "sk-design-system.css").read_text(encoding="utf-8")
    assert bundled_css_1 == bundled_css_2
    core_css = (STATIC_SOURCE_DIR / "css" / "sk-design-system.css").read_text(encoding="utf-8")
    assert bundled_css_1.startswith(core_css.rstrip())
    assert bundled_css_1 == core_css.rstrip() + "\n"
    assert ext_text.strip() not in bundled_css_1
    assert ".kakeibo-shell" not in bundled_css_1
    shipped = out1 / "assets" / "css" / "extensions" / "kakeibo.css"
    assert shipped.read_text(encoding="utf-8") == ext_text

    manifest = json.loads((out1 / "manifest.json").read_text(encoding="utf-8"))
    assert "assets/css/extensions/kakeibo.css" in manifest["assets"]
    class_index = json.loads((out1 / "class-index.json").read_text(encoding="utf-8"))
    for cls_name in (
        "kakeibo-shell",
        "zen-desk-frame",
        "sk-journal-rail",
        "sk-balance-sheet",
        "sk-row-popover",
        "sk-disclosure",
    ):
        assert cls_name in class_index["classes"]


def test_build_release_preserves_prior_output_on_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    out = tmp_path / "dist"
    build_release(out, version="v0.1.0", git_sha="goodsha")
    sentinel = out / "manifest.json"
    original_bytes = sentinel.read_bytes()

    import folio.bundle as bundle_mod

    def boom(*args, **kwargs):
        raise RuntimeError("simulated render failure")

    monkeypatch.setattr(bundle_mod, "render_static", boom)
    with pytest.raises(RuntimeError, match="simulated render failure"):
        build_release(out, version="v0.2.0", git_sha="badsha")

    assert sentinel.read_bytes() == original_bytes
    assert json.loads(sentinel.read_text(encoding="utf-8"))["version"] == "v0.1.0"


def test_build_release_preserves_existing_prototype_html_files(tmp_path: Path):
    out = tmp_path / "dist"
    baseline = tmp_path / "dist-baseline"
    build_release(baseline, version="v0.1.0", git_sha="protosha")
    build_release(out, version="v0.1.0", git_sha="protosha")

    proto_a = out / "prototype-budget-ledger.html"
    proto_b = out / "prototype-custom-view.html"
    proto_a.write_text("<!doctype html><html><body>Budget ledger prototype</body></html>", encoding="utf-8")
    proto_b.write_text("<!doctype html><html><body>Custom prototype</body></html>", encoding="utf-8")
    stale_other = out / "stale-non-prototype.html"
    stale_other.write_text("stale", encoding="utf-8")

    build_release(out, version="v0.1.0", git_sha="protosha")

    assert proto_a.is_file()
    assert proto_a.read_text(encoding="utf-8") == "<!doctype html><html><body>Budget ledger prototype</body></html>"
    assert proto_b.is_file()
    assert proto_b.read_text(encoding="utf-8") == "<!doctype html><html><body>Custom prototype</body></html>"
    assert not stale_other.exists()
    assert (out / "manifest.json").read_bytes() == (baseline / "manifest.json").read_bytes()


def test_page_opting_into_extension_links_it_once_without_duplicated_rules(tmp_path: Path):
    import dataclasses

    from folio.fixtures import build_launchpad
    from folio.renderer import render_static

    out = tmp_path / "dist-ext-once"
    build_release(out, version="v0.2.0", git_sha="oncesha")
    core_bundled = (out / "assets" / "css" / "sk-design-system.css").read_text(encoding="utf-8")
    assert ".kakeibo-shell" not in core_bundled

    opted = dataclasses.replace(build_launchpad(), extensions=("kakeibo",))
    html = render_static(opted, static_prefix="assets/")
    assert html.count("assets/css/extensions/kakeibo.css") == 1
    assert (out / "assets" / "css" / "extensions" / "kakeibo.css").is_file()
    plain = render_static(build_launchpad(), static_prefix="assets/")
    assert "extensions/kakeibo.css" not in plain
