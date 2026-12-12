# Folio catalogue overview

The catalogue lives in `src/folio/catalogue.py`. Every entry renders from one shared Django template and is linked to the page patterns that use it, in both directions, and `validate_catalogue()` enforces the links. There are six element groups and nine page patterns.

## Seed elements added in the redesign

Public elements:

| Element | Group | Contract | Notes |
| --- | --- | --- | --- |
| Numbered eyebrow (`eyebrow`) | Foundations | `Eyebrow` | Mono label, optional two-digit number |
| Hairline band (`band`) | Layout | `Band` | Label and heading left, text right, 640px measure |
| Index row (`index-row`) | Content | `IndexRow` | Linked serif title over a one-line caption, optional mono metadata |
| Step list (`step-list`) | Content | `StepItem` | Numbered, bold lead, arrow link |
| Typed link card (`link-card`) | Navigation | `LinkCard` | Note or Essay label |

Internal-app elements:

| Element | Group | Contract | Notes |
| --- | --- | --- | --- |
| App shell (`app-shell`) | Navigation | `AppShell` | Product name, primary navigation, user menu |
| Login with consent gate (`login-screen`) | Forms | `LoginScreen`, `ConsentGate` | New Folio pattern; the application owns authentication |
| KPI strip (`kpi-strip`) | Content | `KpiStrip` | Lifted from the `kakeibo` extension into core as `sk-kpi-*` |
| Shared drawer (`drawer`) | Navigation | `Drawer` | One native dialog docked right, opened with `data-folio-dialog` |
| Grouped status list (`status-list`) | Feedback | `StatusList` | Active, parked, finished, always in that order |

Settings, chat thread, progress bar and quarantine panel are deliberately not in the catalogue.

## Page patterns

The seven earlier patterns remain (Launchpad, Homepage, Reading, Dashboard, Search index, Work journal, Work queues). Two are new: `app` (`AppScreen`, gallery page `?page=app`) and `login` (`LoginScreen`, gallery page `?page=login`). The Homepage and Reading patterns were restyled; Homepage now composes the eyebrow, band, index row, step list and link card elements.

## Extension note

The `kakeibo` stylesheet keeps its own `kakeibo-kpi-*` classes for existing consumers. New work should use `sk-kpi-*` from core. The extension is no longer loaded unless a page names it.
