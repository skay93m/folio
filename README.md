# Folio

Reusable Django 6 UI engine, typed page pattern contracts, source-linked element catalogue, deterministic static release bundler, and static/Playwright verifier for the SK Design System (`ADR 0020`).

## Features

- **Packaged Django app**: Add `"folio"` to `INSTALLED_APPS` to discover templates (`APP_DIRS = True`) and static assets (`sk-design-system.css`, `folio.js`, Bootstrap 5.3.9, self-hosted IBM Plex F3 fonts, and licences).
- **Typed immutable pattern contracts**: `Launchpad`, `Homepage`, `Reading`, `Dashboard`, `SearchIndex`, `WorkJournal`, and `WorkQueue` with fail-fast validation.
- **Dual rendering adapters**: `folio.render(request, page)` for Django / HTMX views and `folio.render_static(page)` for standalone HTML generation.
- **Single-source catalogue**: All 6 Bootstrap-aligned element groups and 7 page pattern inventories linked to one shared Django template partial per entry.
- **Deterministic release bundler & verifier**: `build_release()` emits repeatable `dist/` bundles with SHA-256 `manifest.json`; `verify_target()` runs static + headless Playwright checks.

## Two-door Launchpad and session dialog

Use `Launchpad(layout="two-door", cards=(acquire, review))` for two equally sized
activity doors. They stack on narrow screens. The default layout remains available.
Add `header_actions=(HeaderAction("Switch context and sync", "session-tools"),)`
and `dialogs=(Dialog("session-tools", "Session tools", "app/session_tools.html"),)`.
Import these contracts from `folio`. Dialog IDs must be unique and every header
trigger must reference a declared dialog.

The reusable `folio/includes/dialog.html` template uses native modal semantics,
Escape dismissal and an explicit close button. `folio.js` opens it with
`showModal()` and wraps Tab and Shift+Tab between its visible, enabled controls.
The consumer content template receives the rendering context
and owns context selection, secondary links, CSRF-protected forms and sync state.
Folio provides no persistence or synchronisation behaviour. For partial updates,
retain the page header and replace the Launchpad region containing its dialogs.

## Retrieval and tutorial reading

Set `Reading.study_markdown` to plain text using this small study dialect:

````text
sk: This is my explanation of the concept.

> [!tutor]
> What evidence supports your explanation?

```quiz
What should you do before revealing an answer?
---
Recall and write your own answer first.
```
````

Each quiz requires a question, one `---` separator, an answer and a closing fence.
It renders a labelled response field and a keyboard-accessible answer disclosure.
Responses stay in the page, with no saving, grading or network calls. Learner and
tutor turns have explicit labels as well as distinct styling. All text is escaped.
This field supports the documented study dialect, not general Markdown or HTML.
Use `body_html` for trusted HTML from an existing Markdown pipeline. The catalogue
contains live examples and source snippets for all three new entries.

## Verification

Run `uv run pytest` on the host for browser and deterministic checks.
Inside macOS Seatbelt, run `SEATBELT_SANDBOX=1 uv run pytest`; Chromium and local
server tests are skipped because the sandbox blocks their process rendezvous.
Build and check the static release with `noem folio build --repo .` and
`noem folio verify --repo . --static-only`. The host must run the browser checks
before publication.
