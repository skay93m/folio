# Folio architecture guide

This guide records how Folio fits together after the ADR 0020 amendment of 2026-12-12 (contracts and redesign, step 2). Folio is a typed pattern library: pages and elements are immutable dataclasses, each rendered by one Django template, listed in one catalogue and checked by one verifier.

## Layers

1. Contracts (`src/folio/contracts.py`, `src/folio/scaffold.py`) hold the data a page or element needs. Construction validates it.
2. `PageShell` is the written interface of every page attribute the renderer reads. A contract declares only the fields it needs.
3. The renderer (`src/folio/renderer.py`) resolves a shell, picks asset URLs and renders `folio/base.html` with the page partial.
4. The catalogue (`src/folio/catalogue.py`) renders every element from the same template the pages use.
5. The verifier (`src/folio/verifier.py`) runs static HTML checks and headless browser checks.
6. The schema exporter (`src/folio/schema.py`) describes every contract as JSON Schema.

## Visual decisions

- The palette is unchanged: `#F7F6F2` paper, D1 graphite `#17191C`, coral `#FF4F40`.
- IBM Plex Sans is the body and UI face. IBM Plex Serif sets display headings, note titles and Reading prose, in Regular only. IBM Plex Mono sets small eyebrows and metadata. No new font files were added.
- Reading section headings (`h2`, `h3`) inside the note body are IBM Plex Sans semibold, not Serif. This is deliberate: Serif is for the note title and the prose, while in-prose headings act as navigation landmarks in the UI face. Switching them to Serif would also change print output, which this redesign keeps unchanged, so it was not done.
- Public pages use hairline-divided bands with a numbered mono eyebrow. From 768px the container is 960px, with a label column of about 280px and content on the right. Running text, index rows and paragraphs are capped at 640px. Note pages (Reading) are a single 640px column. Below 768px everything stacks at full width.
- The public header is sticky and holds the wordmark, Notes, Source and the theme toggle. It has no search and no decorative imagery. Socials moved to the footer.
- Layout, type and header rules are screen-only, so print output is unchanged. The only intentional print difference is the public homepage, which is a new layout.

## Theme

A page opts in with `follow_system_theme` (the `Homepage` contract and standalone `Reading` notes do). A short inline script in `<head>` sets `data-bs-theme` before first paint from `localStorage["folio-theme"]`, else `prefers-color-scheme`, else the page's own `theme`. The toggle applies the change at once and stores the explicit choice, with no reload and no query string. The script is omitted when `include_scripts` is false. Gallery and prototype pages keep a fixed theme and the `?theme=` query string, which the verifier depends on.

## Extensions

Extension stylesheets under `static/folio/css/extensions/` are opt-in. A contract names them in `extensions` (`extensions=("kakeibo",)`); the default is none and an unknown name fails at construction. The verifier flags a page that links an extension but uses none of the classes only that extension defines.

## Mermaid

`include_mermaid` is authoritative. The renderer loads the Mermaid runtime only when the page reports it true, or when the caller forces it with `extra_context["has_mermaid"]`. The earlier content scan is removed, so a downstream page type that does not declare `include_mermaid` no longer loads Mermaid. `ScaffoldPage.include_mermaid` is true when `body_html` or any variant holds a diagram.

## Agent prototyping

Agents prototype only as typed contracts filled with data, never HTML or CSS. A page written by an agent sets `author="agent"`, which renders `<meta name="folio-author" content="agent">`. The verifier fails an agent page that carries raw `body_html` (a `ScaffoldPage` body or variant, or `Reading.body_html`), which the templates mark with a `folio-raw:body_html` comment. Raw `body_html` stays an owner-only escape hatch.

A missing element is recorded as a `CatalogueRequest`: name, summary, what it is needed for, the closest existing element and an optional sketch. Folio defines and validates the record and exports its schema. The consuming repository stores the filled records, for example one JSON file per request, because requests name that repository's own screens and Folio stays free of downstream names.

## Schema export

`folio.contract_json_schema(contract)`, `folio.export_json_schemas()` and `folio.write_json_schemas(dir)` produce draft 2020-12 schemas for every dataclass in `contracts.py` and `scaffold.py`. The `folio-schema` command lists contracts, prints one schema or writes them all. Schemas cover fields, required sets and literal choices; rules in `__post_init__` (sentence case, faux-style tags, cross-field checks) apply when the data is loaded into the contract. There is no React renderer.

## Adding an element

1. Add a contract with validation to `contracts.py` and export it from `folio/__init__.py`.
2. Add a template under `includes/elements/` that reads the contract through one context name.
3. Add CSS with `sk-*` class names to `sk-design-system.css`, with print left alone.
4. Add a `CatalogueEntry` with a context, list it in the pattern inventories that use it, and add a fixture or gallery page.
5. Run `scripts/check`.
