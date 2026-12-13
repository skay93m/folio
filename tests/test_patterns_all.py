"""Slice 2 tests: All nine pattern contracts, validations, fixtures, and templates."""

import re
from dataclasses import replace
from pathlib import Path

import pytest
from django.test import Client, RequestFactory

import folio
from folio.contracts import (
    AttentionItem,
    Dashboard,
    Homepage,
    HomepageNoteItem,
    JournalPreviewEntry,
    MarginNote,
    MetricCard,
    ProvenanceEntry,
    QueueCategory,
    QueueRow,
    Reading,
    ReadingRelation,
    ReadingSection,
    SearchFacet,
    SearchFacetValue,
    SearchFilter,
    SearchIndex,
    SearchRecord,
    SocialLink,
    TrendSeries,
    WorkJournal,
    WorkQueue,
    WorkStep,
)
from folio.fixtures import PATTERN_KEYS, get_pattern_page
from folio.navigation import resolve_pattern_key


def test_study_markup_retrieval_and_tutorial_turns():
    page = Reading(
        eyebrow="Lesson",
        title="Retrieval practice",
        meta=(),
        study_markdown=(
            "sk: My <script>claim</script>\n\n"
            "> [!tutor] sonnet 5.5:\n"
            "> What evidence supports it?\n\n"
            "> [!tutor] agy: Confirmed inline feedback.\n\n"
            "> [!tutor]\n"
            "> Bare tutor prompt.\n\n"
            "```quiz\n"
            "id: sample-q1\n"
            'question: "1. What is <script>two</script> plus two?"\n'
            "options:\n"
            '  A: "Three."\n'
            '  B: "Four."\n'
            '  C: "Five."\n'
            '  D: "Six."\n'
            "answer: B\n"
            'explanation: "Two plus two equals four."\n'
            "```"
        ),
    )
    for html in (
        folio.render_static(page),
        folio.render(RequestFactory().get("/"), page).content.decode("utf-8"),
    ):
        assert 'class="sk-learner-turn"' in html
        assert 'class="sk-tutor-callout"' in html
        assert "Tutor · sonnet 5.5" in html
        assert "Tutor · agy" in html
        assert "Confirmed inline feedback." in html
        assert "Bare tutor prompt." in html
        assert 'data-quiz-id="sample-q1"' in html
        assert 'data-quiz-answer="B"' in html
        assert "<legend>1. What is &lt;script&gt;two&lt;/script&gt; plus two?</legend>" in html
        assert 'value="A"' in html
        assert 'value="B"' in html
        assert 'value="C"' in html
        assert 'value="D"' in html
        assert "Four." in html
        assert 'class="sk-quiz-explanation" hidden' in html
        assert "Two plus two equals four." in html
        assert 'data-quiz-score="true"' in html
        assert 'data-quiz-reset="true"' in html
        assert "&lt;script&gt;" in html
        assert "<script>claim" not in html
        assert "<script>two" not in html
    with pytest.raises(ValueError, match="quiz"):
        replace(page, study_markdown="```quiz\nMissing fields\n```")


def test_quiz_id_validation_uniqueness_and_distinct_fallback_names():
    no_ids = Reading(
        eyebrow="Lesson",
        title="Two quizzes",
        meta=(),
        study_markdown=(
            "```quiz\n"
            'question: "First?"\n'
            "options:\n"
            '  A: "Yes"\n'
            '  B: "No"\n'
            "answer: A\n"
            'explanation: "First explanation."\n'
            "```\n\n"
            "```quiz\n"
            "id: quiz-2\n"
            'question: "Second?"\n'
            "options:\n"
            '  A: "Yes"\n'
            '  B: "No"\n'
            "answer: B\n"
            'explanation: "Second explanation."\n'
            "```\n\n"
            "```quiz\n"
            'question: "Third?"\n'
            "options:\n"
            '  A: "Yes"\n'
            '  B: "No"\n'
            "answer: A\n"
            'explanation: "Third explanation."\n'
            "```"
        ),
    )
    html = folio.render_static(no_ids)
    names = re.findall(r'name="(sk-quiz-[^"]+)"', html)
    assert len(names) == 6  # 2 radios per quiz x 3 quizzes
    assert len(set(names)) == 3
    assert set(names) == {"sk-quiz-quiz-1", "sk-quiz-quiz-2", "sk-quiz-quiz-3"}

    with pytest.raises(ValueError, match="duplicate"):
        Reading(
            eyebrow="Lesson",
            title="Duplicate IDs",
            meta=(),
            study_markdown=(
                '```quiz\nid: dup-1\nquestion: "Q1"\noptions:\n  A: "1"\n  B: "2"\nanswer: A\nexplanation: "E1"\n```\n\n'
                '```quiz\nid: dup-1\nquestion: "Q2"\noptions:\n  A: "1"\n  B: "2"\nanswer: B\nexplanation: "E2"\n```'
            ),
        )

    with pytest.raises(ValueError, match="ID"):
        Reading(
            eyebrow="Lesson",
            title="Bad ID",
            meta=(),
            study_markdown='```quiz\nid: 123 invalid\nquestion: "Q1"\noptions:\n  A: "1"\n  B: "2"\nanswer: A\nexplanation: "E1"\n```',
        )


@pytest.mark.parametrize(
    "source",
    [
        '```quiz\nid: q1\nquestion: "Q?"\noptions:\n  A: "1"\n  B: "2"\nanswer: B\nexplanation: "E"\n',
        '```quiz\nid: q1\nquestion: "Q?"\noptions:\n  A: "1"\n  B: "2"\nanswer: Z\nexplanation: "E"\n```',
        '```quiz\nid: q1\nquestion: "Q?"\noptions:\n  A: "1"\nanswer: A\nexplanation: "E"\n```',
        '```quiz\nid: q1\nquestion: "Q?"\noptions:\n  A: "1"\n  B: "2"\nanswer: A\n```',
        "```mermaid\nflowchart LR\nA --> B",
        "```mermaid\n\n```",
        "> [!tutor]",
        "> [!tutor] sonnet 5.5:",
        "sk:",
    ],
)
def test_incomplete_study_blocks_fail_at_construction(source):
    with pytest.raises(ValueError):
        Reading(eyebrow="Lesson", title="Practice", meta=(), study_markdown=source)


def test_mermaid_diagram_container_and_offline_script_inclusion():
    study_page = Reading(
        eyebrow="Lesson",
        title="Mermaid flow",
        meta=(),
        study_markdown="```mermaid\nflowchart LR\n  A[Read] --> B[Recall]\n```",
    )
    body_page = Reading(
        eyebrow="Lesson",
        title="Markdown mermaid",
        meta=(),
        body_html='<figure class="sk-mermaid"><pre class="mermaid">flowchart LR\n  A --> B</pre></figure>',
    )
    for page in (study_page, body_page):
        html = folio.render_static(page)
        assert 'class="sk-mermaid"' in html
        assert 'class="mermaid"' in html
        assert "vendor/mermaid.min.js" in html
        assert "cdn.jsdelivr.net" not in html
        assert "unpkg.com" not in html

    scriptless = replace(body_page, include_scripts=False)
    assert "<script" not in folio.render_static(scriptless)

    plain = Reading(eyebrow="Note", title="Plain text", meta=(), body_html="<p>No diagram.</p>")
    assert "vendor/mermaid.min.js" not in folio.render_static(plain)

    prose_mention = Reading(
        eyebrow="Note",
        title="Prose mention",
        meta=(),
        body_html="<p>We use mermaid syntax in other lessons.</p>",
    )
    assert "vendor/mermaid.min.js" not in folio.render_static(prose_mention)

    code_fence = Reading(
        eyebrow="Note",
        title="Fenced diagram",
        meta=(),
        body_html='<pre><code class="language-mermaid">flowchart LR\n  A --> B</code></pre>',
    )
    assert "vendor/mermaid.min.js" in folio.render_static(code_fence)

    from folio.catalogue import build_catalogue_detail_page

    primary_detail = build_catalogue_detail_page("primary-action")
    mermaid_detail = build_catalogue_detail_page("mermaid-diagram")
    assert "vendor/mermaid.min.js" not in folio.render_static(primary_detail)
    assert "vendor/mermaid.min.js" in folio.render_static(mermaid_detail)


@pytest.mark.parametrize("pattern", ["reading", "homepage"])
def test_editorial_metadata_and_script_opt_out(pattern):
    page = replace(
        get_pattern_page(pattern),
        lang="cy",
        meta_description='A "quoted" description',
        canonical_url="https://example.com/note/",
        author_meta="Sample Author",
        citation_date="2026-11-23",
        include_scripts=False,
    )
    for html in (
        folio.render_static(page, extra_context={"page_title": "Site title"}),
        folio.render(RequestFactory().get("/"), page).content.decode(),
    ):
        assert '<html lang="cy"' in html
        assert 'name="description" content="A &quot;quoted&quot; description"' in html
        assert 'name="author" content="Sample Author"' in html
        assert 'name="citation_author" content="Sample Author"' in html
        assert f'name="citation_title" content="{page.title}"' in html
        assert 'name="citation_date" content="2026-11-23"' in html
        assert 'rel="canonical" href="https://example.com/note/"' in html
        assert "<script" not in html
    with pytest.raises(ValueError, match="lang"):
        replace(page, lang=" ")
    default_html = folio.render_static(get_pattern_page(pattern))
    assert '<html lang="en-GB"' in default_html
    assert "<script src=" in default_html
    assert 'name="citation_title"' not in default_html


def test_homepage_long_form_links_replace_fallback_prose():
    page = get_pattern_page("homepage")
    note = HomepageNoteItem("essay", "A longer essay", "23 November 2026", "Essay summary.", "/essay/")
    html = folio.render_static(replace(page, long_form_notes=(note,)))
    assert 'href="/essay/"' in html
    assert '<span class="sk-link-card-title">A longer essay</span>' in html
    assert "Essay summary." in html
    assert page.long_form_paragraphs[0] not in html
    assert page.long_form_paragraphs[0] in folio.render_static(replace(page, long_form_notes=()))


def test_public_sources_use_generic_consumer_names():
    root = Path(__file__).resolve().parent.parent
    private_names = ("place" + "mat", "cock" + "pit", "study" + "_coach")
    for directory in (root / "src", root / "tests"):
        for path in directory.rglob("*"):
            if path.is_file() and "__pycache__" not in path.parts:
                content = path.read_bytes().lower()
                assert not any(name.encode() in content for name in private_names), path


def test_markdown_reading_renders_without_synthetic_sections():
    page = Reading(
        eyebrow="Note",
        title="A Markdown note",
        meta=(),
        body_html='<p>A note with <a href="/source/">a source</a>.</p>',
    )
    html = folio.render_static(page)
    assert '<div class="sk-reading-body"><p>A note with' in html
    assert 'class="abstract"' not in html
    assert ">Contents</div>" not in html
    with pytest.raises(ValueError, match="sections|body_html"):
        Reading(eyebrow="Note", title="Empty note", meta=(), body_html="  ")
    with pytest.raises(ValueError, match="faux-style Serif"):
        Reading(eyebrow="Note", title="Styled note", meta=(), body_html="<p><em>Text</em></p>")


def test_faux_serif_tags_rejected_in_reading_and_homepage_prose():
    with pytest.raises(ValueError, match="faux-style Serif"):
        Reading(
            eyebrow="Working note · Design",
            title="Clean prose check",
            meta=("22 November 2026",),
            abstract="Contains <em>forbidden</em> emphasis.",
            sections=(
                ReadingSection(
                    id="sec-1",
                    heading="First section",
                    paragraphs=("Clean paragraph.",),
                ),
            ),
        )

    with pytest.raises(ValueError, match="faux-style Serif"):
        ReadingSection(
            id="sec-1",
            heading="First section",
            paragraphs=("Contains <strong>bold</strong> tag.",),
        )

    with pytest.raises(ValueError, match="faux-style Serif"):
        Homepage(
            author_name="Sample Author",
            headline="Role · Focus",
            statement_paragraphs=("Clean paragraph.",),
            now_heading="Now",
            now_paragraphs=("Working.",),
            notes_heading="Notes",
            notes_intro="Includes <strong>bold</strong> tag.",
            notes=(),
            long_form_heading="Long-form notes",
            long_form_paragraphs=("Drafting.",),
            socials=(),
        )

    with pytest.raises(ValueError, match="faux-style Serif"):
        Homepage(
            author_name="Sample Author",
            headline="Role · Focus",
            statement_paragraphs=("Includes <em>italic</em> tag.",),
            now_heading="Now",
            now_paragraphs=("Working.",),
            notes_heading="Notes",
            notes_intro="Short notes.",
            notes=(),
            long_form_heading="Long-form notes",
            long_form_paragraphs=("Drafting.",),
            socials=(),
        )


def test_required_aria_labels_and_semantic_roles_validated_across_patterns():
    with pytest.raises(ValueError, match="aria_label"):
        SocialLink(label="GitHub", href="https://github.com/example", icon="github", aria_label="")

    with pytest.raises(ValueError, match="semantic role"):
        MetricCard(label="Done", value="10", comparison="Up 2", role="critical")  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="semantic role"):
        SearchRecord(
            title="Item",
            record_type="note",
            topic="Design",
            status="Active",
            status_role="unknown",  # type: ignore[arg-type]
            excerpt="Summary.",
            href="?page=reading",
        )

    with pytest.raises(ValueError, match="semantic role"):
        QueueRow(
            id="HK-1",
            queue="housekeeping",
            title="Check queue",
            status="Ready",
            status_role="bad",  # type: ignore[arg-type]
            priority="Normal",
            owner="Owner",
            age="1 day",
            context="Context.",
        )

    with pytest.raises(ValueError, match="chart_aria_label"):
        Dashboard(
            eyebrow="Dashboard",
            title="Overview",
            intro="Check direction.",
            periods=(
                TrendSeries(
                    period_key="week",
                    period_label="This week",
                    labels=("Mon", "Tue"),
                    completed=(1, 2),
                    arrived=(1, 1),
                    metrics=(MetricCard("Done", "3", "On track", "success"),),
                ),
            ),
            selected_period="week",
            chart_title="Work flow",
            chart_subtitle="Sample",
            chart_aria_label=" ",
            attention_heading="Attention",
            attention_items=(AttentionItem("Check", "Desc", "Open", "?page=queue", "warning"),),
            direction_eyebrow="Direction",
            direction_text="Stay focused.",
        )

    with pytest.raises(ValueError, match="table_caption"):
        WorkQueue(
            eyebrow="Queues",
            title="Work queues",
            intro="Review items.",
            categories=(QueueCategory("housekeeping", "Daily housekeeping", "Routine."),),
            selected_category="housekeeping",
            rows=(),
            table_caption="",
        )


def test_reading_conditionally_omits_empty_relations():
    base_reading = Reading(
        eyebrow="Working note · Design",
        title="Quiet interface",
        meta=("22 November 2026", "Draft"),
        abstract="Short abstract.",
        provenance=(ProvenanceEntry("AI contribution", "Sample provenance."),),
        sections=(
            ReadingSection(
                id="claim",
                heading="The claim",
                paragraphs=("First paragraph.",),
            ),
        ),
        margin_notes=(MarginNote("1 · Note", "Margin detail."),),
        back_href="?page=homepage",
    )
    html_without_relations = folio.render_static(base_reading)
    assert "sk-reading-relations" not in html_without_relations
    assert "Back to homepage" in html_without_relations
    assert 'class="abstract"' in html_without_relations
    assert 'class="article-provenance"' in html_without_relations

    populated_reading = Reading(
        eyebrow=base_reading.eyebrow,
        title=base_reading.title,
        meta=base_reading.meta,
        abstract=base_reading.abstract,
        provenance=base_reading.provenance,
        sections=base_reading.sections,
        margin_notes=base_reading.margin_notes,
        backlinks=(ReadingRelation("Homepage", "?page=homepage"),),
        similar_links=(ReadingRelation("Reference", "https://example.com", external=True),),
    )
    html_with_relations = folio.render_static(populated_reading)
    assert "sk-reading-relations" in html_with_relations
    assert "Backlinks" in html_with_relations
    assert "Similar links" in html_with_relations


@pytest.mark.django_db
def test_all_nine_fixtures_render_through_gallery_view():
    assert set(PATTERN_KEYS) == {
        "launchpad",
        "homepage",
        "reading",
        "dashboard",
        "search",
        "work",
        "queue",
        "app",
        "login",
    }
    client = Client()
    for key in PATTERN_KEYS:
        page = get_pattern_page(key)
        static_html = folio.render_static(page)
        assert "prototype-controls" not in static_html
        response = client.get(f"/?page={key}")
        assert response.status_code == 200
        body = response.content.decode("utf-8")
        assert page.title in body or getattr(page, "author_name", "") in body

    homepage_html = folio.render_static(get_pattern_page("homepage"))
    assert "sk-spatial-shell" in homepage_html
    assert "sk-gwern-folio" in homepage_html
    assert "sk-site-footer" in homepage_html
    assert "sk-public-nav" in homepage_html
    assert "sk-footer-socials" in homepage_html
    assert "sk-header-socials" not in homepage_html


def test_reading_footnotes_always_render_unique_non_empty_ids():
    reading = Reading(
        eyebrow="Working note · Design",
        title="Footnote ID check",
        meta=("22 November 2026",),
        abstract="Short abstract.",
        sections=(
            ReadingSection(
                id="sec-1",
                heading="Section one",
                paragraphs=("Paragraph one.",),
            ),
        ),
        margin_notes=(
            MarginNote("1 · Implicit first", "First margin note."),
            MarginNote("2 · Explicit", "Second margin note.", footnote_id="custom-fn-2"),
            MarginNote("3 · Implicit third", "Third margin note."),
        ),
    )
    html = folio.render_static(reading)
    ids = re.findall(r'<p id="([^"]*)" class="article-footnote">', html)
    assert ids == ["footnote-1", "custom-fn-2", "footnote-3"]
    assert all(ids)
    assert len(set(ids)) == len(ids)


def test_search_index_work_journal_and_work_queue_ssr_state():
    # 1. SearchIndex: facet-driven <select> options and SSR active_filters
    search_page = SearchIndex(
        eyebrow="Search",
        title="Search records",
        intro="Filter records.",
        facets=(
            SearchFacet("topic", (SearchFacetValue("Design", 1),)),
            SearchFacet("status", (SearchFacetValue("Active", 1),)),
        ),
        modes=("Notes", "Observations"),
        selected_mode="Notes",
        records=(
            SearchRecord(
                title="Design note",
                record_type="note",
                topic="Design",
                status="Active",
                status_role="success",
                excerpt="Summary.",
                href="?page=reading",
            ),
        ),
        active_filters=(SearchFilter("topic", "contains", "Des"),),
    )
    search_html = folio.render_static(search_page)
    assert '<option value="topic">topic</option>' in search_html
    assert '<option value="status">status</option>' in search_html
    assert '<option value="type">type</option>' not in search_html
    assert '<option value="topic" selected>topic</option>' in search_html
    assert '<option value="contains" selected>contains</option>' in search_html
    assert 'value="Des"' in search_html

    # 2. WorkJournal: #work-count reflects scope == "work", not total entries
    journal_page = WorkJournal(
        eyebrow="Work",
        title="Work journal",
        intro="Track steps.",
        task_heading="Task",
        task_description="Do the work.",
        status_badges=(("In progress", "info"),),
        steps=(WorkStep("s1", "Step 1", "First step."),),
        journal_date_label="Journal",
        journal_path="journals/today.md",
        work_scope_label="[work/test]",
        general_scope_label="[general]",
        entries=(
            JournalPreviewEntry(scope="work", text="Work entry."),
            JournalPreviewEntry(scope="general", text="General entry 1."),
            JournalPreviewEntry(scope="general", text="General entry 2."),
        ),
    )
    journal_html = folio.render_static(journal_page)
    assert '<span id="all-count">3</span>' in journal_html
    assert '<span id="work-count">1</span>' in journal_html

    # 3. WorkQueue: accurate SSR category_counts and consistent data-queue-name
    queue_page = get_pattern_page("queue")
    queue_html = folio.render_static(queue_page)
    assert 'aria-label="3 outstanding items">3</span>' in queue_html
    assert 'aria-label="2 outstanding items">2</span>' in queue_html
    assert 'data-queue="housekeeping" data-queue-name="Daily housekeeping"' in queue_html
    assert 'data-queue="analysis" data-queue-name="Analysis needed"' in queue_html
    assert '<span id="queue-count" role="status">3 items in this view</span>' in queue_html

    # 4. Shared pattern key alias resolution
    assert resolve_pattern_key("writing") == "work"
    assert resolve_pattern_key("index") == "search"
    assert resolve_pattern_key("unknown", default="launchpad") == "launchpad"


@pytest.mark.django_db
def test_django_and_static_renders_expose_extension_css_assets():
    from django.contrib.staticfiles import finders

    found = finders.find("folio/css/extensions/kakeibo.css")
    assert found is not None and Path(found).is_file()

    page = replace(get_pattern_page("launchpad"), extensions=("kakeibo",))
    django_html = folio.render(RequestFactory().get("/"), page).content.decode("utf-8")
    assert "/static/folio/css/sk-design-system.css" in django_html
    assert "/static/folio/css/extensions/kakeibo.css" in django_html

    static_html = folio.render_static(page, static_prefix="assets/")
    assert 'href="assets/css/sk-design-system.css"' in static_html
    assert 'href="assets/css/extensions/kakeibo.css"' in static_html

    plain = folio.render_static(get_pattern_page("launchpad"), static_prefix="assets/")
    assert "css/extensions/" not in plain
