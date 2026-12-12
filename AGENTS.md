# folio Agent Guide

`folio` is the SK Design System Django 6 UI engine, typed pattern contract library, element catalogue, static release bundler, and static/Playwright verifier. Normative governance and accepted ADRs live in `~/Home` (`ADR 0002`, Lex Superior; `ADR 0020`, SK Design System; `ADR 0021`, Public Git Opsec); repository invariants live in [CODING_STANDARDS.md](CODING_STANDARDS.md).

## Module layout

- `src/folio/__init__.py`: public package API, `__version__`, and alphabetically sorted `__all__` exports.
- `src/folio/contracts.py`: immutable page pattern dataclasses (`Launchpad`, `Homepage`, `Reading`, `Dashboard`, `SearchIndex`, `WorkJournal`, `WorkQueue`, `AppScreen`, `LoginScreen`), the typed element contracts (`Eyebrow`, `Band`, `IndexRow`, `StepItem`, `LinkCard`, `AppShell`, `ConsentGate`, `KpiStrip`, `Drawer`, `StatusList`), `CatalogueRequest`, and construction-time validators, plus `PageShell`, the written interface of every page attribute the renderer reads (with defaults), the authoritative `include_mermaid` trigger, `extensions` and `author`.
- `src/folio/assets.py`: opt-in extension stylesheet discovery (`extension_stylesheet_urls(static_prefix, extensions=...)`), used by the renderer and available to downstream adapters.
- `src/folio/schema.py`: JSON Schema export for every contract (`contract_json_schema`, `export_json_schemas`, `write_json_schemas`, and the `folio-schema` command).
- `src/folio/renderer.py`: dual rendering adapters (`render` for Django/HTMX, `render_static` for standalone HTML) and standalone Django setup.
- `src/folio/catalogue.py`: six Bootstrap-aligned element groups, nine pattern inventories, CSS class index (`build_class_index`), and template/contract validation (`validate_catalogue`).
- `src/folio/fixtures.py`: Git-tracked sample fixtures for all nine page patterns.
- `src/folio/navigation.py`: canonical pattern keys, legacy aliases, and gallery navigation context builder.
- `src/folio/bundle.py`: deterministic `dist/` release bundler (`build_release`), `BuildManifest`, and Obsidian bundle staging.
- `src/folio/obsidian.py`: one-way CSS token parser, WCAG AA contrast check, F3 font embedder, and Obsidian theme builder, sync, and vault drift verifier.
- `src/folio/verifier.py`: unified static and headless Playwright verifier (`verify_target`) for HTML files, URLs, and Obsidian vaults.
- `src/folio/server.py`: loopback HTTP prototype server (`start_prototype_server`) serving prototype directories and `/assets/`.
- `src/folio/views.py`, `src/folio/urls.py`, `src/folio/apps.py`: Django app configuration, reference gallery views, and URL routes.
- `src/folio/templates/`, `src/folio/static/folio/`: SK Design System templates, `sk-design-system.css`, `folio.js`, Bootstrap 5.3.9, and IBM Plex F3 fonts.
- `docs/architecture/`: the architecture guide and the element catalogue overview.
- `folio_site/`: standalone Django project settings and root URLs for local gallery and test runs.

## Verification commands

- Run `scripts/check` before every push; CI calls the same script (ruff check, ruff format, pytest).
- Static lint: `uv run --frozen ruff check src tests`
- Format check: `uv run --frozen ruff format --check src tests`
- Full test suite: `uv run --frozen pytest -q`

## Behaviour rules agents must know

- Extensions are opt-in. A page loads an extension stylesheet only when its contract names it in `extensions` (for example `extensions=("kakeibo",)`); the default is none, and an unknown name fails at construction. The verifier flags a page that links an extension but uses none of its classes.
- Release bundle change for bundle users: `assets/css/sk-design-system.css` now contains core CSS only. Extension stylesheets ship separately at `assets/css/extensions/<name>.css` and are linked by a page only when it opts in through `extensions`, so a page never receives the rules twice. Anything that relied on extension rules being inside the bundled `sk-design-system.css` must now opt in. `class-index.json` still lists extension classes.
- `include_mermaid` is authoritative. The renderer loads Mermaid only when the page reports `include_mermaid` true; there is no content scan any more, so a downstream page type that never declares `include_mermaid` does not load Mermaid. `ScaffoldPage.include_mermaid` counts `body_html` as well as variants. `extra_context["has_mermaid"]` still overrides either way. This is an intended behaviour change from the earlier additive trigger.
- Agents prototype only as typed contracts filled with data, never HTML or CSS. Set `author="agent"`; the verifier fails an agent page that uses raw `body_html` (`ScaffoldPage.body_html`, variants, or `Reading.body_html`). Raw `body_html` stays an owner-only escape hatch.
- When an element is missing, an agent files a `CatalogueRequest` (a typed record, with a JSON Schema) instead of inventing markup. Folio defines the record; the consuming repository stores the filled records, one JSON file per request, because requests name that repository's own screens.
- Theme: pages with `follow_system_theme` (the public homepage and standalone Reading notes) set the theme before first paint from `localStorage` (`folio-theme`), else `prefers-color-scheme`, else light. The toggle applies at once and stores the choice, with no reload and no query string. Gallery and prototype pages keep a fixed theme and the `?theme=` query string, which the verifier relies on.
- Export contract schemas with `uv run --frozen folio-schema --list`, `folio-schema <Contract>` or `folio-schema --out <dir>`. Schemas describe fields and choices; `__post_init__` rules still apply when the data is loaded into the contract.
- Typography roles: IBM Plex Sans is the body and UI face; IBM Plex Serif sets display headings, note titles and Reading prose (Regular only, no faux bold or italic); IBM Plex Mono sets small eyebrows and metadata. Layout and type changes are screen-only so print output is unchanged.

## Conventions

- Run Python, lint, and tests through `uv run --frozen`.
- Keep `skay93m/folio` strictly public (`ADR 0021`); see [CODING_STANDARDS.md](CODING_STANDARDS.md) for repository invariants and `~/Home/docs/agents/standards.md` for universal engineering and prose rules.
- Follow British English, zero em dashes, and zero body horizontal dividing lines in documentation and comments.
- Land code changes via branches and pull requests referencing Linear `ENG-<N>` (`ADR 0023`).
