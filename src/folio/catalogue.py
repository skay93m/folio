"""Single-source element catalogue and deterministic link validation (#156, #157)."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from html.parser import HTMLParser
from importlib import import_module
from pathlib import Path
from typing import Any, Literal

from django.template import TemplateDoesNotExist
from django.template.loader import get_template, render_to_string

from folio.contracts import (
    MERMAID_ENTRY_ID,
    AppShell,
    Band,
    ConsentGate,
    Dialog,
    Drawer,
    Eyebrow,
    IndexRow,
    KpiItem,
    KpiStrip,
    Launchpad,
    LaunchpadCard,
    LinkCard,
    LoginScreen,
    NavItem,
    PrintMode,
    StatusGroup,
    StatusItem,
    StatusList,
    StepItem,
    ThemeMode,
    UserMenu,
    validate_print_mode,
    validate_theme,
)
from folio.renderer import ensure_django_setup
from folio.study import parse_study_markup

ElementGroupKey = Literal[
    "foundations",
    "layout",
    "content",
    "forms",
    "navigation",
    "feedback",
]

PatternInventoryKey = Literal[
    "launchpad",
    "homepage",
    "reading",
    "dashboard",
    "search",
    "work-journal",
    "work-queues",
    "app",
    "login",
]

MaturityLevel = Literal["Reference", "Production source", "Shared adoption"]

ELEMENT_GROUPS: dict[ElementGroupKey, str] = {
    "foundations": "Foundations",
    "layout": "Layout and containment",
    "content": "Content and editorial",
    "forms": "Forms and controls",
    "navigation": "Navigation and structure",
    "feedback": "Feedback and accessibility",
}


class CatalogueValidationError(ValueError):
    """Raised when catalogue entries or pattern inventories fail validation."""


@dataclass(frozen=True, slots=True)
class CatalogueEntry:
    """Single-source UI element backed by one live Django template partial."""

    id: str
    title: str
    group: ElementGroupKey
    purpose: str
    constraints: tuple[str, ...]
    maturity: MaturityLevel
    production_owner: str
    release_dependency: str
    template_name: str
    python_usage: str
    used_in_patterns: tuple[PatternInventoryKey, ...]
    context: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class PatternInventory:
    """Registered page pattern connected to its typed contract, template, and elements."""

    key: PatternInventoryKey
    name: str
    purpose: str
    maturity: MaturityLevel
    ownership_note: str
    dataclass_path: str
    template_name: str
    entry_ids: tuple[str, ...]
    gallery_href: str = ""


CATALOGUE_ENTRIES: tuple[CatalogueEntry, ...] = (
    CatalogueEntry(
        id="theme-roles",
        title="Theme roles",
        group="foundations",
        purpose="Map approved Light (#F7F6F2) and D1 Dark (#17191C) roles into Bootstrap 5 tokens.",
        constraints=(
            "Preserve WCAG 2.2 AA contrast for ink, muted text, links, and control borders.",
            "Keep brand coral #FF4F40 paired with dark ink #271B24.",
        ),
        maturity="Reference",
        production_owner="Folio foundations",
        release_dependency="folio==0.2.0 (sk-design-system.css)",
        template_name="folio/includes/elements/theme_roles.html",
        python_usage='Launchpad(..., theme="light", print_mode="colour")',
        used_in_patterns=(
            "launchpad",
            "homepage",
            "reading",
            "dashboard",
            "search",
            "work-journal",
            "work-queues",
        ),
    ),
    CatalogueEntry(
        id="typography-spacing",
        title="Typography and spacing",
        group="foundations",
        purpose="Use self-hosted F3 fonts (IBM Plex Sans, Serif, Mono) with faux-style guards and --sk-block-gap.",
        constraints=(
            "Never use <em>, <strong>, <i>, or <b> inside IBMPlexSerif-Regular prose.",
            "Use sentence-case left-aligned headings across all viewports.",
        ),
        maturity="Reference",
        production_owner="Folio foundations",
        release_dependency="folio==0.2.0 (fonts/ + sk-design-system.css)",
        template_name="folio/includes/elements/typography_spacing.html",
        python_usage='Reading(..., abstract="Clean Serif text without faux tags.")',
        used_in_patterns=("homepage", "reading", "dashboard"),
    ),
    CatalogueEntry(
        id="ten-colour-families",
        title="Ten approved colour families",
        group="foundations",
        purpose="Apply the ten approved families for categorical charts, pastel light surfaces, and semantic states.",
        constraints=(
            "Pair state colour with explicit words and redundant markers.",
            "Use neutral D1 surface in dark mode with named dark accent marks.",
        ),
        maturity="Reference",
        production_owner="Folio foundations",
        release_dependency="folio==0.2.0 (approved-palette.json)",
        template_name="folio/includes/elements/ten_colour_families.html",
        python_usage='MetricCard(label="Completed", value="28", comparison="+4", role="success")',
        used_in_patterns=("dashboard", "work-queues"),
    ),
    CatalogueEntry(
        id="contained-grid",
        title="Contained responsive grid",
        group="layout",
        purpose="Provide centred canvases and adaptive two-column splits that stack cleanly at 390px.",
        constraints=(
            "Add a side pane only when its content directly supports the active task.",
            "Ensure zero horizontal page overflow at desktop and 390px widths.",
        ),
        maturity="Reference",
        production_owner="Folio layout",
        release_dependency="folio==0.2.0 (bootstrap.min.css + sk-design-system.css)",
        template_name="folio/includes/elements/contained_grid.html",
        python_usage="Launchpad(title=..., intro=..., cards=(LaunchpadCard(...),))",
        used_in_patterns=("launchpad", "dashboard", "search", "work-journal", "work-queues"),
    ),
    CatalogueEntry(
        id="two-door-launchpad",
        title="Two-door Launchpad",
        group="layout",
        purpose="Keep two primary activity doors on a calm responsive canvas.",
        constraints=("Provide exactly two cards; secondary tools belong in a header dialog.",),
        maturity="Reference",
        production_owner="Folio layout",
        release_dependency="folio==0.2.0 (Launchpad.layout)",
        template_name="folio/patterns/launchpad.html",
        python_usage='Launchpad(..., layout="two-door", cards=(acquire, review))',
        used_in_patterns=("launchpad",),
        context={
            "page": Launchpad(
                title="Choose an activity",
                intro="Give one activity your full attention.",
                layout="two-door",
                cards=(
                    LaunchpadCard(
                        "Practice / acquire",
                        "Build understanding through retrieval.",
                        "?page=reading",
                    ),
                    LaunchpadCard(
                        "Review / defend",
                        "Explain and defend your reasoning.",
                        "?page=reading",
                    ),
                ),
            )
        },
    ),
    CatalogueEntry(
        id="study-blocks",
        title="Retrieval quiz and tutorial turns",
        group="content",
        purpose="Grade multiple-choice retrieval checks deterministically on-page and distinguish learner reasoning from labelled tutor prompts.",
        constraints=(
            "Study markup is escaped plain text, with no raw HTML.",
            "Quiz grading and score counts run deterministically in folio.js with zero runtime LLM or network calls.",
        ),
        maturity="Reference",
        production_owner="Folio reading pattern",
        release_dependency="folio==0.2.0 (Reading.study_markdown + folio.js)",
        template_name="folio/includes/study_blocks.html",
        python_usage='Reading(..., study_markdown=\'sk: My explanation\\n\\n> [!tutor] sonnet 5.5:\\n> Why?\\n\\n```quiz\\nid: q1\\nquestion: "Question?"\\noptions:\\n  A: "First"\\n  B: "Second"\\nanswer: B\\nexplanation: "Because."\\n```\')',
        used_in_patterns=("reading",),
        context={
            "quiz_count": 1,
            "study_blocks": parse_study_markup(
                "sk: I can explain my reasoning.\n\n"
                "> [!tutor] sonnet 5.5:\n"
                "> What evidence supports your claim?\n\n"
                "```quiz\n"
                "id: catalogue-q1\n"
                'question: "What should you do when an automated check fails?"\n'
                "options:\n"
                '  A: "Ignore the warning."\n'
                '  B: "Inspect the cause before proceeding."\n'
                '  C: "Delete the failing test."\n'
                '  D: "Disable verification."\n'
                "answer: B\n"
                'explanation: "Inspecting the root cause preserves correctness without silent regressions."\n'
                "```"
            ),
        },
    ),
    CatalogueEntry(
        id="mermaid-diagram",
        title="Mermaid diagram container",
        group="content",
        purpose="Render offline Mermaid diagrams with responsive containment and light/dark theme sync.",
        constraints=(
            "Use vendored vendor/mermaid.min.js with zero external CDN requests.",
            "Sync Mermaid theme (neutral vs dark) with [data-bs-theme].",
        ),
        maturity="Reference",
        production_owner="Folio reading pattern",
        release_dependency="folio==0.2.0 (vendor/mermaid.min.js + folio.js)",
        template_name="folio/includes/elements/mermaid_diagram.html",
        python_usage='Reading(..., study_markdown="```mermaid\\nflowchart LR\\n  Read --> Recall\\n```")',
        used_in_patterns=("reading",),
        context={"diagram": "flowchart LR\n  Read --> Recall\n  Recall --> Defend"},
    ),
    CatalogueEntry(
        id="boxed-abstract",
        title="Boxed abstract and top provenance",
        group="content",
        purpose="Present Gwern-inspired boxed summary and collapsible AI/revision provenance above long-form prose.",
        constraints=(
            "Place .article-provenance directly after .abstract and before article sections.",
            "Omit .sk-reading-relations entirely when backlinks and similar_links are empty.",
        ),
        maturity="Reference",
        production_owner="Folio reading pattern",
        release_dependency="folio==0.2.0 (patterns/reading.html)",
        template_name="folio/includes/elements/boxed_abstract.html",
        python_usage="Reading(..., abstract=..., provenance=(ProvenanceEntry(...),))",
        used_in_patterns=("homepage", "reading"),
    ),
    CatalogueEntry(
        id="structured-table",
        title="Structured responsive table",
        group="content",
        purpose="Keep tabular records inside .table-responsive with an explicit caption and scoped headers.",
        constraints=(
            "Always provide <caption> and <th scope='col'>.",
            "Repeat <thead> when printing across pages.",
        ),
        maturity="Reference",
        production_owner="Folio content",
        release_dependency="folio==0.2.0 (sk-design-system.css)",
        template_name="folio/includes/elements/structured_table.html",
        python_usage='WorkQueue(..., table_caption="Work items in the selected queue")',
        used_in_patterns=("dashboard", "work-queues"),
    ),
    CatalogueEntry(
        id="primary-action",
        title="Primary action",
        group="forms",
        purpose="Express the primary commitment action on Monzo coral (#FF4F40) with accessible dark ink (#271B24).",
        constraints=(
            "Use a clear verb phrase explaining the action.",
            "Maintain a 3px high-contrast keyboard focus ring via :focus-visible.",
            "Limit to one primary action per decision surface.",
        ),
        maturity="Reference",
        production_owner="Folio forms",
        release_dependency="folio==0.2.0 (sk-design-system foundations)",
        template_name="folio/includes/elements/primary_action.html",
        context={"label": "Review work"},
        python_usage='{% include "folio/includes/elements/primary_action.html" with label="Review work" %}',
        used_in_patterns=("search", "work-journal", "work-queues"),
    ),
    CatalogueEntry(
        id="labelled-input",
        title="Labelled form input",
        group="forms",
        purpose="Pair every form control with an explicit <label> and aria-describedby helper text.",
        constraints=(
            "Never rely solely on placeholder text as a label.",
            "Use 1px solid --sk-control-border (#7B7B89 light / #6D747E dark) for non-text contrast.",
        ),
        maturity="Reference",
        production_owner="Folio forms",
        release_dependency="folio==0.2.0 (sk-design-system.css)",
        template_name="folio/includes/elements/labelled_input.html",
        python_usage='SearchIndex(..., search_aria_label="Search record text")',
        used_in_patterns=("search", "work-journal", "work-queues"),
    ),
    CatalogueEntry(
        id="status-badge",
        title="Semantic status badge",
        group="navigation",
        purpose="Communicate Ready, Waiting, Completed, Blocked, and Neutral states using words plus approved colours.",
        constraints=(
            "Validate status_role against ('success', 'warning', 'error', 'info', 'neutral').",
            "Always display status text so colour-blind and monochrome print readers retain meaning.",
        ),
        maturity="Reference",
        production_owner="Folio navigation & state",
        release_dependency="folio==0.2.0 (contracts.SemanticRole)",
        template_name="folio/includes/elements/status_badge.html",
        python_usage='QueueRow(..., status="Ready", status_role="info")',
        used_in_patterns=("launchpad", "dashboard", "search", "work-journal", "work-queues"),
    ),
    CatalogueEntry(
        id="disclosure-dialog",
        title="Contextual disclosure and dialog",
        group="navigation",
        purpose="Reveal supporting context or ticket details progressively without cluttering the primary canvas.",
        constraints=(
            "Keep critical actions outside collapsed disclosures.",
            "Provide an accessible close button with aria-label on every dialog.",
        ),
        maturity="Reference",
        production_owner="Folio navigation",
        release_dependency="folio==0.2.0 (bootstrap.bundle.min.js)",
        template_name="folio/includes/elements/disclosure_dialog.html",
        python_usage='ProvenanceEntry(summary="AI contribution", detail="...")',
        used_in_patterns=("reading", "dashboard", "work-journal", "work-queues"),
    ),
    CatalogueEntry(
        id="native-dialog",
        title="Secondary actions and native dialog",
        group="navigation",
        purpose="Open context switching, secondary tools and session controls from header actions.",
        constraints=(
            "Use a labelled native dialog with an explicit close action and Escape support.",
            "Consumer templates own context controls and form submission.",
        ),
        maturity="Reference",
        production_owner="Folio navigation",
        release_dependency="folio==0.2.0 (Dialog, HeaderAction, folio.js)",
        template_name="folio/includes/elements/native_dialog.html",
        python_usage='Launchpad(..., header_actions=(HeaderAction("Session tools", "session-tools"),), dialogs=(Dialog("session-tools", "Session tools", "app/session.html"),))',
        used_in_patterns=("launchpad",),
        context={
            "dialog": Dialog(
                "catalogue-session",
                "Session tools",
                "folio/includes/elements/session_tools.html",
            )
        },
    ),
    CatalogueEntry(
        id="semantic-alert",
        title="Semantic feedback alert",
        group="feedback",
        purpose="Explain local save confirmation or failure clearly with role='status' or role='alert'.",
        constraints=(
            "Retain user input when a save fails.",
            "Explain state in plain language as well as border/surface role colour.",
        ),
        maturity="Production source",
        production_owner="Consuming application journal save feedback; Folio reference",
        release_dependency="folio==0.2.0 (sk-design-system.css)",
        template_name="folio/includes/elements/semantic_alert.html",
        python_usage='WorkJournal(..., preview_notice="Sample journal · Memory-only preview")',
        used_in_patterns=("work-journal",),
    ),
    CatalogueEntry(
        id="empty-state",
        title="Empty state",
        group="feedback",
        purpose="Explain why no records match or appear and suggest the next step calmly.",
        constraints=(
            "Keep copy concise and actionable.",
            "Distinguish zero matching filters from an empty source dataset.",
        ),
        maturity="Reference",
        production_owner="Folio feedback",
        release_dependency="folio==0.2.0 (sk-design-system.css)",
        template_name="folio/includes/elements/empty_state.html",
        python_usage="SearchIndex(...) / WorkQueue(...)",
        used_in_patterns=("search", "work-journal", "work-queues"),
    ),
    CatalogueEntry(
        id="eyebrow",
        title="Numbered eyebrow",
        group="foundations",
        purpose="Label a band or page with a small mono eyebrow, optionally numbered, above its heading.",
        constraints=(
            "Use IBM Plex Mono at 0.85rem in sentence case; never all-caps.",
            "Number bands in reading order with two digits.",
        ),
        maturity="Reference",
        production_owner="Folio foundations",
        release_dependency="folio==0.2.0 (contracts.Eyebrow + sk-design-system.css)",
        template_name="folio/includes/elements/eyebrow.html",
        python_usage='Eyebrow(label="About", number="01")',
        used_in_patterns=("homepage", "app", "login"),
        context={"eyebrow": Eyebrow(label="About", number="01")},
    ),
    CatalogueEntry(
        id="band",
        title="Hairline band",
        group="layout",
        purpose="Divide a public page into hairline-ruled bands: label and heading left, running text right.",
        constraints=(
            "At 768px and wider use a 960px container with a 280px label column; below 768px stack at full width.",
            "Cap running text, index rows and paragraphs at 640px.",
        ),
        maturity="Reference",
        production_owner="Folio layout",
        release_dependency="folio==0.2.0 (contracts.Band + sk-design-system.css)",
        template_name="folio/includes/elements/band.html",
        python_usage='Band(id="about", number="01", label="About", heading="A calm start", paragraphs=("...",))',
        used_in_patterns=("homepage",),
        context={
            "band": Band(
                id="catalogue-band",
                number="01",
                label="About",
                heading="A calm start",
                paragraphs=(
                    "Each band opens with a numbered mono eyebrow and a serif heading in the left column.",
                    "Running text sits on the right and never runs wider than 640px.",
                ),
            )
        },
    ),
    CatalogueEntry(
        id="index-row",
        title="Index row",
        group="content",
        purpose="List notes or pages as a linked title over a one-line caption, with optional mono metadata.",
        constraints=(
            "Keep the caption to one line of plain text (at most 200 characters).",
            "Use Plex Serif for the title and Plex Sans for the caption.",
        ),
        maturity="Reference",
        production_owner="Folio content",
        release_dependency="folio==0.2.0 (contracts.IndexRow + sk-design-system.css)",
        template_name="folio/includes/elements/index_row.html",
        python_usage='IndexRow(title="A quiet interface", caption="How restrained controls support reading.", href="/notes/quiet/")',
        used_in_patterns=("homepage",),
        context={
            "rows": (
                IndexRow(
                    title="A quiet interface leaves room for thought",
                    caption="How restrained controls support sustained reading.",
                    href="?page=reading",
                    meta="22 November 2026",
                ),
                IndexRow(
                    title="Single-source pattern examples",
                    caption="Keeping live previews and fixtures bound to one template.",
                    href="?page=reading",
                    meta="21 November 2026",
                ),
            )
        },
    ),
    CatalogueEntry(
        id="step-list",
        title="Step list",
        group="content",
        purpose="Show a short numbered sequence with a bold lead, supporting text and an optional arrow link.",
        constraints=(
            "Keep the list to a handful of steps; each step has a lead and one sentence.",
            "Give a link label that names the destination, not just 'here'.",
        ),
        maturity="Reference",
        production_owner="Folio content",
        release_dependency="folio==0.2.0 (contracts.StepItem + sk-design-system.css)",
        template_name="folio/includes/elements/step_list.html",
        python_usage='StepItem(lead="Read the catalogue.", text="Every element renders from one template.", href="/catalogue/", link_label="Open catalogue")',
        used_in_patterns=("homepage",),
        context={
            "steps": (
                StepItem(
                    "Read the catalogue.",
                    "Every element renders from one template.",
                    "?page=elements",
                    "Open catalogue",
                ),
                StepItem("Fill a contract.", "Prototype with typed data, never HTML or CSS."),
                StepItem("Verify the page.", "Run the static and browser checks before sharing."),
            )
        },
    ),
    CatalogueEntry(
        id="link-card",
        title="Typed link card",
        group="navigation",
        purpose="Point to a Note or an Essay with a mono type label, serif title and one-line caption.",
        constraints=(
            "The type label is exactly Note or Essay.",
            "Keep the caption to one line of plain text.",
        ),
        maturity="Reference",
        production_owner="Folio navigation",
        release_dependency="folio==0.2.0 (contracts.LinkCard + sk-design-system.css)",
        template_name="folio/includes/elements/link_card.html",
        python_usage='LinkCard(kind="Essay", title="From seedling to edition", caption="How a long essay matures.", href="/essays/seedling/")',
        used_in_patterns=("homepage",),
        context={
            "cards": (
                LinkCard(
                    "Essay", "From seedling to revised edition", "How a long essay matures over time.", "?page=reading"
                ),
                LinkCard(
                    "Note",
                    "Plain-text notebooks that outlast their tools",
                    "Why durable formats help slow thinking.",
                    "?page=reading",
                ),
            )
        },
    ),
    CatalogueEntry(
        id="app-shell",
        title="App shell",
        group="navigation",
        purpose="Give internal apps one top bar with the product name, primary navigation and a user menu.",
        constraints=(
            "Mark at most one navigation item as current; it renders with aria-current='page'.",
            "The user menu is a native disclosure that closes on Escape and outside click.",
        ),
        maturity="Reference",
        production_owner="Folio navigation",
        release_dependency="folio==0.2.0 (contracts.AppShell + sk-design-system.css + folio.js)",
        template_name="folio/includes/elements/app_shell.html",
        python_usage='AppScreen(..., shell=AppShell(product_name="Workbench", nav=(NavItem("Overview", "/", current=True),), user=UserMenu(name="Sam")))',
        used_in_patterns=("app",),
        context={
            "shell": AppShell(
                product_name="Workbench",
                nav=(
                    NavItem("Overview", "?page=app", current=True),
                    NavItem("Queues", "?page=queue"),
                    NavItem("Journal", "?page=work"),
                ),
                user=UserMenu(
                    name="Sam Reed",
                    detail="sam@example.com",
                    items=(NavItem("Account", "#account"), NavItem("Sign out", "#sign-out")),
                ),
            )
        },
    ),
    CatalogueEntry(
        id="login-screen",
        title="Login with consent gate",
        group="forms",
        purpose="Collect credentials only after the person accepts a consent statement; the application owns authentication.",
        constraints=(
            "The consent checkbox is required natively; the submit button stays enabled and focusable, and folio.js shows a hint when submission is blocked.",
            "Folio renders the form and never stores or validates credentials.",
        ),
        maturity="Reference",
        production_owner="Folio forms",
        release_dependency="folio==0.2.0 (contracts.LoginScreen + folio.js)",
        template_name="folio/includes/elements/login_screen.html",
        python_usage='LoginScreen(title="Sign in", intro="Use your work account.", consent=ConsentGate(statement="...", checkbox_label="I agree"))',
        used_in_patterns=("login",),
        context={
            "login": LoginScreen(
                title="Sign in",
                intro="Use your work account to continue.",
                product_name="Workbench",
                consent=ConsentGate(
                    statement="This workspace records activity to support your work. Read how it is used before signing in.",
                    checkbox_label="I have read and accept this statement",
                    policy_label="Privacy statement",
                    policy_href="#privacy",
                ),
                help_links=(NavItem("Reset password", "#reset"), NavItem("Ask for access", "#access")),
            )
        },
    ),
    CatalogueEntry(
        id="kpi-strip",
        title="KPI strip",
        group="content",
        purpose="Show one to six headline figures in a single row, each with a label, a mono value and a note.",
        constraints=(
            "Use between one and six figures; pair every accent colour with a text label.",
            "Values render in tabular Plex Mono and never wrap.",
        ),
        maturity="Production source",
        production_owner="Folio content (lifted from the kakeibo extension)",
        release_dependency="folio==0.2.0 (contracts.KpiStrip + sk-design-system.css)",
        template_name="folio/includes/elements/kpi_strip.html",
        python_usage='KpiStrip(aria_label="Month so far", items=(KpiItem("Spent", "1,240", note="of 1,800", accent="coral"),))',
        used_in_patterns=("app",),
        context={
            "strip": KpiStrip(
                aria_label="Month so far",
                items=(
                    KpiItem("Fixed costs", "1,240", "Paid on the 1st", "blue"),
                    KpiItem("Saved", "320", "Target 400", "green"),
                    KpiItem("Variable", "412", "Of 600 planned", "coral"),
                    KpiItem("This week", "86", "Resets Monday", "gold"),
                    KpiItem("Balance", "2,068", "After all items", "ink"),
                ),
            )
        },
    ),
    CatalogueEntry(
        id="drawer",
        title="Shared drawer",
        group="navigation",
        purpose="Open one side drawer for item details from any row without leaving the screen.",
        constraints=(
            "Use one drawer per screen; rows open it with data-folio-dialog.",
            "Provide a labelled Close button; Escape and backdrop click also close it.",
        ),
        maturity="Reference",
        production_owner="Folio navigation",
        release_dependency="folio==0.2.0 (contracts.Drawer + folio.js)",
        template_name="folio/includes/elements/drawer.html",
        python_usage='Drawer(id="details", title="Item details", template_name="app/item_details.html")',
        used_in_patterns=("app",),
        context={"drawer": Drawer("catalogue-drawer", "Item details", "folio/includes/drawer_sample.html")},
    ),
    CatalogueEntry(
        id="status-list",
        title="Grouped status list",
        group="feedback",
        purpose="List items grouped as active, parked and finished, each with a status badge and an optional drawer trigger.",
        constraints=(
            "Groups always appear in the order active, parked, finished.",
            "Every badge carries words as well as colour.",
        ),
        maturity="Reference",
        production_owner="Folio feedback",
        release_dependency="folio==0.2.0 (contracts.StatusList + sk-design-system.css)",
        template_name="folio/includes/elements/status_list.html",
        python_usage='StatusList(aria_label="Projects", groups=(StatusGroup("active", "Active", items=(StatusItem("Site refresh", "On track", "success"),)),))',
        used_in_patterns=("app",),
        context={
            "status_list": StatusList(
                aria_label="Projects by state",
                groups=(
                    StatusGroup(
                        "active",
                        "Active",
                        (
                            StatusItem(
                                "Site refresh",
                                "On track",
                                "success",
                                "Bands and type roles.",
                                "Due Friday",
                                "?page=work",
                            ),
                            StatusItem("Import review", "Needs input", "warning", "Waiting on a sample file."),
                        ),
                    ),
                    StatusGroup(
                        "parked", "Parked", (StatusItem("Calendar sync", "Parked", "neutral", "Revisit next quarter."),)
                    ),
                    StatusGroup(
                        "finished", "Finished", (StatusItem("Colour audit", "Done", "success", "", "Closed 3 Nov"),)
                    ),
                ),
            )
        },
    ),
)

PATTERN_INVENTORIES: dict[PatternInventoryKey, PatternInventory] = {
    "launchpad": PatternInventory(
        key="launchpad",
        name="Launchpad",
        purpose="Choose one activity and give it your full attention without sidebar clutter.",
        maturity="Reference",
        ownership_note="Consuming application initial validation scope uses a minimal 1-card Launchpad + Housekeeping queue.",
        dataclass_path="folio.contracts.Launchpad",
        template_name="folio/patterns/launchpad.html",
        entry_ids=("theme-roles", "contained-grid", "status-badge", "two-door-launchpad", "native-dialog"),
        gallery_href="/?page=launchpad",
    ),
    "homepage": PatternInventory(
        key="homepage",
        name="Homepage · Stage 1",
        purpose="Cardless 760px editorial homepage with icon-only socials, Writer's Diet bio, Notes, Now, and static footer.",
        maturity="Reference",
        ownership_note="Reference template for syafiqkay.com Stage 1 (ADR 0021); syafiqkay.com owns its published content.",
        dataclass_path="folio.contracts.Homepage",
        template_name="folio/patterns/homepage.html",
        entry_ids=(
            "theme-roles",
            "typography-spacing",
            "boxed-abstract",
            "eyebrow",
            "band",
            "index-row",
            "step-list",
            "link-card",
        ),
        gallery_href="/?page=homepage",
    ),
    "reading": PatternInventory(
        key="reading",
        name="Reading page",
        purpose="Sustained long-form reading with sticky TOC, boxed abstract, top provenance, marginalia, and conditional relations.",
        maturity="Reference",
        ownership_note="Shared Reading template used by both the gallery and Stage 1 note views.",
        dataclass_path="folio.contracts.Reading",
        template_name="folio/patterns/reading.html",
        entry_ids=(
            "theme-roles",
            "typography-spacing",
            "boxed-abstract",
            "disclosure-dialog",
            "study-blocks",
            "mermaid-diagram",
        ),
        gallery_href="/?page=reading",
    ),
    "dashboard": PatternInventory(
        key="dashboard",
        name="Dashboard",
        purpose="Compare period metrics, redundant-encoded trend charts with data tables, and attention links.",
        maturity="Reference",
        ownership_note="Sample demonstration metrics only; consumers supply real domain series.",
        dataclass_path="folio.contracts.Dashboard",
        template_name="folio/patterns/dashboard.html",
        entry_ids=(
            "theme-roles",
            "typography-spacing",
            "ten-colour-families",
            "contained-grid",
            "structured-table",
            "status-badge",
            "disclosure-dialog",
        ),
        gallery_href="/?page=dashboard",
    ),
    "search": PatternInventory(
        key="search",
        name="Index / search",
        purpose="Combine metadata facets, category tabs, and structured field filters over a record index.",
        maturity="Reference",
        ownership_note="Client/server filter structure demonstrated with Git-tracked sample fixtures.",
        dataclass_path="folio.contracts.SearchIndex",
        template_name="folio/patterns/search.html",
        entry_ids=(
            "theme-roles",
            "contained-grid",
            "primary-action",
            "labelled-input",
            "status-badge",
            "empty-state",
        ),
        gallery_href="/?page=search",
    ),
    "work-journal": PatternInventory(
        key="work-journal",
        name="Work with journal",
        purpose="Execute a task checklist alongside contextual journal capture.",
        maturity="Production source",
        ownership_note="Memory-only preview in Folio; the consuming application owns production journal persistence and recovery.",
        dataclass_path="folio.contracts.WorkJournal",
        template_name="folio/patterns/work_journal.html",
        entry_ids=(
            "theme-roles",
            "contained-grid",
            "primary-action",
            "labelled-input",
            "status-badge",
            "disclosure-dialog",
            "semantic-alert",
            "empty-state",
        ),
        gallery_href="/?page=work",
    ),
    "work-queues": PatternInventory(
        key="work-queues",
        name="Work queues",
        purpose="Group actionable items by need, track outstanding counts, and resolve items in a focused dialog.",
        maturity="Reference",
        ownership_note="Consuming application initial validation scope: concise Launchpad + Housekeeping queue.",
        dataclass_path="folio.contracts.WorkQueue",
        template_name="folio/patterns/work_queue.html",
        entry_ids=(
            "theme-roles",
            "ten-colour-families",
            "contained-grid",
            "structured-table",
            "primary-action",
            "labelled-input",
            "status-badge",
            "disclosure-dialog",
            "empty-state",
        ),
        gallery_href="/?page=queue",
    ),
    "app": PatternInventory(
        key="app",
        name="App screen",
        purpose="Give internal apps a shell with navigation and a user menu, a KPI strip, grouped status list and one shared drawer.",
        maturity="Reference",
        ownership_note="Consuming applications supply the data, navigation targets and drawer content template.",
        dataclass_path="folio.contracts.AppScreen",
        template_name="folio/patterns/app_screen.html",
        entry_ids=("eyebrow", "app-shell", "kpi-strip", "drawer", "status-list"),
        gallery_href="/?page=app",
    ),
    "login": PatternInventory(
        key="login",
        name="Login with consent gate",
        purpose="Ask for consent before accepting credentials; the consuming application owns authentication.",
        maturity="Reference",
        ownership_note="Folio renders the form and gate only; it never stores or checks credentials.",
        dataclass_path="folio.contracts.LoginScreen",
        template_name="folio/patterns/login.html",
        entry_ids=("eyebrow", "login-screen"),
        gallery_href="/?page=login",
    ),
}


@dataclass(frozen=True, slots=True)
class RenderedCatalogueEntry:
    """Single-source entry bundled with live HTML and identical escaped snippet."""

    entry: CatalogueEntry
    rendered_html: str
    snippet: str
    detail_href: str
    pattern_links: tuple[PatternInventory, ...]


@dataclass(frozen=True, slots=True)
class CatalogueGroupView:
    """Element group section inside the Folio catalogue page."""

    key: ElementGroupKey
    label: str
    entries: tuple[RenderedCatalogueEntry, ...]


@dataclass(frozen=True, slots=True)
class CataloguePage:
    """Typed page contract for the full SK Design System catalogue."""

    title: str
    eyebrow: str
    intro: str
    groups: tuple[CatalogueGroupView, ...]
    patterns: tuple[PatternInventory, ...]
    home_href: str = "/?page=launchpad"
    home_aria_label: str = "SK launchpad"
    theme: ThemeMode = "light"
    print_mode: PrintMode = "colour"
    show_theme_toggle: bool = True

    pattern_key: str = "elements"
    partial_template: str = "folio/patterns/catalogue.html"

    @property
    def include_mermaid(self) -> bool:
        """True when any listed entry is the Mermaid diagram container."""
        return any(item.entry.id == MERMAID_ENTRY_ID for group in self.groups for item in group.entries)

    def __post_init__(self) -> None:
        validate_theme(self.theme)
        validate_print_mode(self.print_mode)


@dataclass(frozen=True, slots=True)
class CatalogueDetailPage:
    """Typed page contract for inspecting one catalogue entry (e.g. primary-action)."""

    title: str
    eyebrow: str
    rendered_entry: RenderedCatalogueEntry
    back_href: str = "/catalogue/"
    home_href: str = "/?page=launchpad"
    home_aria_label: str = "SK launchpad"
    theme: ThemeMode = "light"
    print_mode: PrintMode = "colour"
    show_theme_toggle: bool = True

    pattern_key: str = "elements"
    partial_template: str = "folio/patterns/catalogue_detail.html"

    @property
    def include_mermaid(self) -> bool:
        """True when the inspected entry is the Mermaid diagram container."""
        return self.rendered_entry.entry.id == MERMAID_ENTRY_ID

    def __post_init__(self) -> None:
        validate_theme(self.theme)
        validate_print_mode(self.print_mode)


def get_catalogue_entries() -> tuple[CatalogueEntry, ...]:
    """Return all registered catalogue entries."""
    return CATALOGUE_ENTRIES


def get_catalogue_entry(entry_id: str) -> CatalogueEntry:
    """Fetch a registered catalogue entry by ID or raise KeyError."""
    for entry in CATALOGUE_ENTRIES:
        if entry.id == entry_id:
            return entry
    raise KeyError(f"Unknown catalogue entry: {entry_id!r}")


def render_entry_example(entry: CatalogueEntry) -> str:
    """Render an entry's single-source Django template partial into HTML."""
    ensure_django_setup()
    return render_to_string(entry.template_name, entry.context).strip()


def _resolve_dotted_symbol(dotted_path: str) -> Any:
    module_path, _, symbol_name = dotted_path.rpartition(".")
    if not module_path or not symbol_name:
        raise ValueError(f"Invalid dotted symbol path: {dotted_path!r}")
    module = import_module(module_path)
    return getattr(module, symbol_name)


def validate_catalogue(
    *,
    entries: tuple[CatalogueEntry, ...] | None = None,
    patterns: tuple[PatternInventory, ...] | None = None,
) -> None:
    """Validate unique IDs, template rendering, dataclass resolution, and bidirectional links."""
    ensure_django_setup()
    entry_list = CATALOGUE_ENTRIES if entries is None else entries
    pattern_list = tuple(PATTERN_INVENTORIES.values()) if patterns is None else patterns
    errors: list[str] = []

    seen_entry_ids: set[str] = set()
    entry_map: dict[str, CatalogueEntry] = {}
    for entry in entry_list:
        if entry.id in seen_entry_ids:
            errors.append(f"Duplicate catalogue entry ID: {entry.id!r}")
            continue
        seen_entry_ids.add(entry.id)
        entry_map[entry.id] = entry

        if entry.group not in ELEMENT_GROUPS:
            errors.append(f"Entry {entry.id!r} references unknown group {entry.group!r}")

        try:
            rendered = render_entry_example(entry)
            if not rendered:
                errors.append(f"Entry {entry.id!r} template {entry.template_name!r} rendered empty HTML")
        except TemplateDoesNotExist:
            errors.append(f"Template not found for entry {entry.id!r}: {entry.template_name!r}")
        except Exception as exc:
            errors.append(f"Error rendering entry {entry.id!r} ({entry.template_name!r}): {exc}")

    covered_groups = {entry.group for entry in entry_list if entry.group in ELEMENT_GROUPS}
    missing_groups = set(ELEMENT_GROUPS.keys()) - covered_groups
    if missing_groups:
        errors.append(f"Element groups with zero entries: {sorted(missing_groups)}")

    seen_pattern_keys: set[str] = set()
    pattern_map: dict[str, PatternInventory] = {}
    for pattern in pattern_list:
        if pattern.key in seen_pattern_keys:
            errors.append(f"Duplicate pattern key: {pattern.key!r}")
            continue
        seen_pattern_keys.add(pattern.key)
        pattern_map[pattern.key] = pattern

        if not pattern.entry_ids:
            errors.append(f"Pattern {pattern.key!r} has an empty entry_ids inventory")

        try:
            get_template(pattern.template_name)
        except TemplateDoesNotExist:
            errors.append(f"Template not found for pattern {pattern.key!r}: {pattern.template_name!r}")

        try:
            _resolve_dotted_symbol(pattern.dataclass_path)
        except Exception as exc:
            errors.append(f"Unresolved dataclass for pattern {pattern.key!r} ({pattern.dataclass_path!r}): {exc}")

        for entry_id in pattern.entry_ids:
            if entry_id not in entry_map:
                errors.append(f"Pattern {pattern.key!r} references unknown entry ID {entry_id!r}")
            elif pattern.key not in entry_map[entry_id].used_in_patterns:
                errors.append(
                    f"Bidirectional link mismatch: pattern {pattern.key!r} lists {entry_id!r}, "
                    f"but entry.used_in_patterns does not include {pattern.key!r}"
                )

    for entry in entry_list:
        for p_key in entry.used_in_patterns:
            if p_key not in pattern_map:
                errors.append(f"Entry {entry.id!r} references unknown pattern {p_key!r}")
            elif entry.id not in pattern_map[p_key].entry_ids:
                errors.append(
                    f"Bidirectional link mismatch: entry {entry.id!r} lists pattern {p_key!r}, "
                    f"but pattern.entry_ids does not include {entry.id!r}"
                )

    if errors:
        raise CatalogueValidationError("; ".join(errors))


def _resolve_pattern_inventories(
    pattern_keys: Iterable[PatternInventoryKey],
    pattern_hrefs: Mapping[str, str] | None = None,
) -> tuple[PatternInventory, ...]:
    resolved: list[PatternInventory] = []
    for key in pattern_keys:
        pat = PATTERN_INVENTORIES[key]
        if pattern_hrefs and key in pattern_hrefs:
            resolved.append(replace(pat, gallery_href=pattern_hrefs[key]))
        else:
            resolved.append(pat)
    return tuple(resolved)


def _render_entry_record(
    entry: CatalogueEntry,
    *,
    detail_prefix: str = "/catalogue/",
    pattern_hrefs: Mapping[str, str] | None = None,
) -> RenderedCatalogueEntry:
    html = render_entry_example(entry)
    if not detail_prefix:
        detail_href = f"{entry.id}.html"
    elif detail_prefix.endswith("/"):
        detail_href = f"{detail_prefix}{entry.id}/"
    else:
        detail_href = f"{detail_prefix}/{entry.id}.html"
    return RenderedCatalogueEntry(
        entry=entry,
        rendered_html=html,
        snippet=html,
        detail_href=detail_href,
        pattern_links=_resolve_pattern_inventories(entry.used_in_patterns, pattern_hrefs),
    )


def build_catalogue_page(
    *,
    theme: ThemeMode = "light",
    print_mode: PrintMode = "colour",
    detail_prefix: str = "/catalogue/",
    home_href: str = "/?page=launchpad",
    pattern_hrefs: Mapping[str, str] | None = None,
) -> CataloguePage:
    """Build the full CataloguePage from single-source entries and pattern inventories."""
    validate_catalogue()
    groups: list[CatalogueGroupView] = []
    for group_key, group_label in ELEMENT_GROUPS.items():
        group_entries = tuple(
            _render_entry_record(
                entry,
                detail_prefix=detail_prefix,
                pattern_hrefs=pattern_hrefs,
            )
            for entry in CATALOGUE_ENTRIES
            if entry.group == group_key
        )
        groups.append(
            CatalogueGroupView(
                key=group_key,
                label=group_label,
                entries=group_entries,
            )
        )

    return CataloguePage(
        title="SK Design System Catalogue",
        eyebrow="Source-linked reuse catalogue",
        intro="Bootstrap 5 provides the structural vocabulary. Each entry below renders its live preview and markup snippet from one shared Django template partial.",
        groups=tuple(groups),
        patterns=_resolve_pattern_inventories(PATTERN_INVENTORIES.keys(), pattern_hrefs),
        home_href=home_href,
        theme=theme,
        print_mode=print_mode,
    )


def build_catalogue_detail_page(
    slug: str,
    *,
    theme: ThemeMode = "light",
    print_mode: PrintMode = "colour",
    back_href: str = "/catalogue/",
    home_href: str = "/?page=launchpad",
    detail_prefix: str = "/catalogue/",
    pattern_hrefs: Mapping[str, str] | None = None,
) -> CatalogueDetailPage:
    """Build a focused detail page for a single catalogue entry."""
    validate_catalogue()
    entry = get_catalogue_entry(slug)
    rendered = _render_entry_record(
        entry,
        detail_prefix=detail_prefix,
        pattern_hrefs=pattern_hrefs,
    )
    return CatalogueDetailPage(
        title=entry.title,
        eyebrow=f"Catalogue · {ELEMENT_GROUPS[entry.group]}",
        rendered_entry=rendered,
        back_href=back_href,
        home_href=home_href,
        theme=theme,
        print_mode=print_mode,
    )


_STATIC_ROOT = Path(__file__).resolve().parent / "static" / "folio"
_CSS_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
_ATTR_BRACKET_RE = re.compile(r"\[[^\]]*\]")
_CLASS_SELECTOR_RE = re.compile(r"\.([A-Za-z_][A-Za-z0-9_-]*)")
_CSS_VAR_RE = re.compile(r"(--(?:sk|bs)-[a-z0-9-]+)\s*:\s*([^;]+);", re.IGNORECASE)

_LAYOUT_PRIMITIVES: dict[str, dict[str, str]] = {
    "page-shell": {
        "role": "Standard full-width app container (max-width 1320px)",
        "pattern": "dashboard|search|work-queues|elements",
    },
    "page-head": {
        "role": "Introductory page header block (max-width 720px)",
        "pattern": "all",
    },
    "site-header": {
        "role": "Top site navigation bar with SK logo and actions",
        "pattern": "all",
    },
    "sk-site-footer": {
        "role": "Static non-sticky site footer",
        "pattern": "all",
    },
    "launchpad": {
        "role": "Centred launchpad canvas (max-width 1040px)",
        "pattern": "launchpad",
    },
    "sk-spatial-shell": {
        "role": "Centred 960px Stage 1 editorial container holding hairline bands",
        "pattern": "homepage",
    },
    "reading-layout": {
        "role": "Single 640px reading column (contents, prose, footnotes)",
        "pattern": "reading",
    },
    "dashboard-grid": {
        "role": "Primary metrics/chart and attention sidebar split",
        "pattern": "dashboard",
    },
    "metrics-grid": {
        "role": "Four-column responsive KPI summary grid",
        "pattern": "dashboard",
    },
    "search-layout": {
        "role": "Facet sidebar and query builder/results split",
        "pattern": "search",
    },
    "work-layout": {
        "role": "Sticky journal pane and focused checklist split",
        "pattern": "work-journal",
    },
    "queue-layout": {
        "role": "Queue category tabs and filterable table split",
        "pattern": "work-queues",
    },
    "catalogue-grid": {
        "role": "Sticky section navigation and single-source element cards",
        "pattern": "elements",
    },
    "surface": {
        "role": "Bordered elevated surface card panel",
        "pattern": "all",
    },
    "row": {
        "role": "Bootstrap 5 responsive grid row paired with col-md-*",
        "pattern": "contained-grid",
    },
    "table-responsive": {
        "role": "Bootstrap 5 horizontal scroll wrapper for structured tables",
        "pattern": "dashboard|work-queues",
    },
    "sk-dialog": {
        "role": "Accessible modal dialog container",
        "pattern": "launchpad|work-queues",
    },
    "sk-two-door": {
        "role": "Two-column two-door focus Launchpad layout",
        "pattern": "launchpad",
    },
    "sk-quiz": {
        "role": "Interactive multiple-choice retrieval block",
        "pattern": "reading",
    },
    "sk-mermaid": {
        "role": "Responsive offline Mermaid diagram container",
        "pattern": "reading",
    },
}


class _HTMLClassCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.classes: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, val in attrs:
            if name == "class" and val:
                self.classes.update(part for part in val.split() if part)


def iter_css_blocks(css_text: str) -> Iterable[tuple[str, str]]:
    """Yield (selector, body) blocks from CSS text after stripping comments."""
    cleaned = _CSS_COMMENT_RE.sub("", css_text)
    depth = 0
    in_quote: str | None = None
    escaped = False
    buf: list[str] = []
    selector = ""

    for ch in cleaned:
        if escaped:
            buf.append(ch)
            escaped = False
            continue
        if in_quote is not None:
            buf.append(ch)
            if ch == "\\":
                escaped = True
            elif ch == in_quote:
                in_quote = None
            continue
        if ch in ("'", '"'):
            in_quote = ch
            buf.append(ch)
            continue
        if ch == "{":
            if depth == 0:
                selector = "".join(buf).strip()
                buf = []
            else:
                buf.append(ch)
            depth += 1
        elif ch == "}":
            if depth > 0:
                depth -= 1
                if depth == 0:
                    yield selector, "".join(buf)
                    selector = ""
                    buf = []
                else:
                    buf.append(ch)
        else:
            buf.append(ch)


def _walk_css_rules(
    css_text: str,
    classes: set[str],
    sk_tokens: dict[str, dict[str, str]],
    bs_tokens: dict[str, dict[str, str]],
    *,
    extract_tokens: bool = True,
) -> None:
    for selector, body in iter_css_blocks(css_text):
        stripped = selector.lstrip()
        if not stripped:
            continue
        if stripped.startswith("@"):
            lowered = stripped.lower()
            if lowered.startswith(("@media", "@supports", "@layer")):
                _walk_css_rules(body, classes, sk_tokens, bs_tokens, extract_tokens=False)
            continue

        cleaned_selector = _ATTR_BRACKET_RE.sub("", selector)
        classes.update(_CLASS_SELECTOR_RE.findall(cleaned_selector))

        if not extract_tokens:
            continue
        parts = [part.strip() for part in selector.split(",")]
        is_light = any(part == ":root" or '[data-bs-theme="light"]' in part for part in parts)
        is_dark = any('[data-bs-theme="dark"]' in part for part in parts)
        if not (is_light or is_dark):
            continue
        mode = "dark" if is_dark and not is_light else "light"
        for var_name, var_val in _CSS_VAR_RE.findall(body):
            target = sk_tokens if var_name.startswith("--sk-") else bs_tokens
            target.setdefault(var_name, {})[mode] = " ".join(var_val.split())


def _extract_html_classes(html: str) -> list[str]:
    collector = _HTMLClassCollector()
    collector.feed(html)
    collector.close()
    return sorted(collector.classes)


def build_class_index(
    *,
    version: str | None = None,
    css_path: Path | None = None,
    palette_path: Path | None = None,
) -> dict[str, Any]:
    """Generate a compact, machine-readable index of SK classes, layout primitives, and tokens."""
    validate_catalogue()
    if version is None:
        from folio import __version__

        resolved_version = __version__
    else:
        resolved_version = version

    resolved_css = css_path or (_STATIC_ROOT / "css" / "sk-design-system.css")
    resolved_palette = palette_path or (_STATIC_ROOT / "approved-palette.json")

    css_cleaned = _CSS_COMMENT_RE.sub("", resolved_css.read_text(encoding="utf-8"))
    classes: set[str] = set()
    sk_tokens: dict[str, dict[str, str]] = {}
    bs_tokens: dict[str, dict[str, str]] = {}
    _walk_css_rules(css_cleaned, classes, sk_tokens, bs_tokens)

    palette_data = json.loads(resolved_palette.read_text(encoding="utf-8"))

    elements: dict[str, dict[str, Any]] = {}
    for entry in CATALOGUE_ENTRIES:
        rendered = render_entry_example(entry)
        elements[entry.id] = {
            "title": entry.title,
            "group": entry.group,
            "classes": _extract_html_classes(rendered),
            "patterns": list(entry.used_in_patterns),
        }

    patterns: dict[str, dict[str, Any]] = {
        key: {
            "name": pat.name,
            "template": pat.template_name,
            "dataclass": pat.dataclass_path,
            "elements": list(pat.entry_ids),
        }
        for key, pat in PATTERN_INVENTORIES.items()
    }

    return {
        "version": resolved_version,
        "classes": sorted(classes),
        "layout_primitives": _LAYOUT_PRIMITIVES,
        "tokens": {
            "sk": dict(sorted(sk_tokens.items())),
            "bootstrap": dict(sorted(bs_tokens.items())),
            "palette": palette_data,
        },
        "elements": elements,
        "patterns": patterns,
    }
