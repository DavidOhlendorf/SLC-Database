from collections import defaultdict

from django.db.models import F, Prefetch, Q
from django.db.models.functions import Lower

from pages.models import (
    WavePage,
    WavePageQuestion,
    WavePageWave,
)
from questions.models import Keyword

from .questions import search_questions, questions_matching_keywords


# Suche nach Seiten basierend auf Seitennamen und zugeordneten Fragen einschließlich deren Schlagwörtern.
def search_pages(
    q: str,
    wave_ids=None,
    question_search_result=None,
    keyword_ids=None,
):

    q = (q or "").strip()
    wave_ids = list(wave_ids or [])
    keyword_ids = list(keyword_ids or [])

    if not q and not keyword_ids:
        return [], {}

    q_lower = q.lower()

    base_queryset = WavePage.objects.all()

    if wave_ids:
        base_queryset = base_queryset.filter(
            waves__id__in=wave_ids
        )

    # Bei kombiniertem Schlagwort- und Freitextfilter
    # dürfen nur Seiten mit passenden Schlagwörtern
    # als direkte Seitennamen-Treffer erscheinen.
    keyword_page_wave_ids = defaultdict(set)
    pagename_queryset = base_queryset

    if q and keyword_ids:
        keyword_links = WavePageQuestion.objects.filter(
            wave_page__in=base_queryset,
            question_id__in=(
                questions_matching_keywords(keyword_ids)
                .values("id")
            ),
        )

        if wave_ids:
            keyword_links = keyword_links.filter(
                waves__id__in=wave_ids
            )

        for page_id, wave_id in keyword_links.values_list(
            "wave_page_id",
            "waves__id",
        ).distinct():
            matching_waves = keyword_page_wave_ids[page_id]

            if wave_id is not None:
                matching_waves.add(wave_id)

        pagename_queryset = pagename_queryset.filter(
            id__in=keyword_page_wave_ids.keys()
        )

    # Direkte Seitennamen-Treffer nur bei Freitextsuche
    pagename_rows = []

    if q:
        pagename_rows = (
            pagename_queryset
            .annotate(pagename_lower=Lower("pagename"))
            .filter(
                Q(pagename_lower__startswith=q_lower)
                | Q(pagename_lower__contains=q_lower)
            )
            .values_list("id", "pagename_lower")
        )

    pagename_scores = {}

    for page_id, pagename_lower in pagename_rows:
        if pagename_lower == q_lower:
            score = 1.2
        elif pagename_lower.startswith(q_lower):
            score = 1.1
        else:
            score = 0.95

        pagename_scores[page_id] = max(
            pagename_scores.get(page_id, 0.0),
            score,
        )

    # Inhaltliche Treffer werden vom vorhandenen Fragenservice ermittelt.
    # Damit gelten dieselben Regeln für Fragetext und Keywords.
    # In der globalen Suche können bereits berechnete Fragentreffer
    # übergeben werden. Bei alleiniger Seitensuche ermittelt der
    # Service die Fragentreffer selbst.
    if question_search_result is None:
        matched_questions, question_score_map = search_questions(
            q=q,
            wave_ids=wave_ids,
            include_keywords=True,
            keyword_ids=keyword_ids,
        )
    else:
        matched_questions, question_score_map = question_search_result


    matched_question_ids = {
        question.id
        for question in matched_questions
    }

    page_question_scores = defaultdict(float)
    page_question_wave_ids = defaultdict(set)

    if matched_question_ids:
        matching_link_queryset = WavePageQuestion.objects.filter(
            wave_page__in=base_queryset,
            question_id__in=matched_question_ids,
        )

        # Die Frage muss auf dieser Seite ausdrücklich der ausgewählten
        # Welle zugeordnet sein.
        if wave_ids:
            matching_link_queryset = (
                matching_link_queryset.filter(
                    waves__id__in=wave_ids
                )
            )

        matching_link_rows = (
            matching_link_queryset
            .values(
                "wave_page_id",
                "question_id",
                "waves__id",
            )
            .distinct()
        )

        for row in matching_link_rows:
            page_id = row["wave_page_id"]
            question_id = row["question_id"]
            wave_id = row["waves__id"]

            # Inhaltliche Treffer bleiben etwas unter einem direkten
            # Seitennamen-Treffer gewichtet.
            page_question_scores[page_id] = max(
                page_question_scores[page_id],
                question_score_map.get(question_id, 0.0) * 0.9,
            )

            if wave_id is not None:
                page_question_wave_ids[page_id].add(wave_id)

    candidate_ids = (
        set(pagename_scores)
        | set(page_question_scores)
    )

    if not candidate_ids:
        return [], {}

    relevance_scores = {
        page_id: max(
            pagename_scores.get(page_id, 0.0),
            page_question_scores.get(page_id, 0.0),
        )
        for page_id in candidate_ids
    }

    # Wellen- und Modulinformationen für die spätere Ergebnisanzeige.
    all_wave_links = (
        WavePageWave.objects
        .select_related("wave__survey", "module")
        .order_by(
            F("wave__survey__year").desc(nulls_last=True),
            F("wave__start_date").desc(nulls_last=True),
            "wave__cycle",
            "wave__instrument",
            "sort_order",
            "id",
        )
    )

    displayed_wave_links = all_wave_links

    if wave_ids:
        displayed_wave_links = displayed_wave_links.filter(
            wave_id__in=wave_ids
        )

    # Passende Fragen vorbereiten, damit später auf der Seitenkarte
    # nachvollziehbar ist, warum die Seite gefunden wurde.
    matching_question_filter = Q(
        question_id__in=matched_question_ids
    )

    if keyword_ids and pagename_scores:
        matching_question_filter |= Q(
            wave_page_id__in=pagename_scores.keys(),
            question_id__in=(
                questions_matching_keywords(keyword_ids)
                .values("id")
            ),
        )
        
    matching_question_links = (
        WavePageQuestion.objects
        .filter(matching_question_filter)
        .distinct()
        .select_related("question")
        .prefetch_related(
            Prefetch(
                "question__keywords",
                queryset=Keyword.objects.order_by("name"),
            )
        )
        .order_by("sort_order", "id")
    )

    if wave_ids:
        matching_question_links = (
            matching_question_links
            .filter(waves__id__in=wave_ids)
            .distinct()
        )

    matched_pages = list(
        base_queryset
        .filter(id__in=candidate_ids)
        .only(
            "id",
            "pagename",
            "questionnaire_part",
            "page_heading",
            "introduction",
        )
        .prefetch_related(
            Prefetch(
                "wave_links",
                queryset=all_wave_links,
                to_attr="search_all_wave_links",
            ),
            Prefetch(
                "wave_links",
                queryset=displayed_wave_links,
                to_attr="search_display_wave_links",
            ),
            Prefetch(
                "page_questions",
                queryset=matching_question_links,
                to_attr="search_matching_question_links",
            ),
        )
        .distinct()
    )

    for page in matched_pages:
        page.relevance = relevance_scores.get(page.id, 0.0)

        if page.id in pagename_scores:
            if keyword_ids:
                page.search_match_wave_ids = set(
                    keyword_page_wave_ids.get(page.id, set())
                )
            else:
                page.search_match_wave_ids = {
                    link.wave_id
                    for link in page.search_all_wave_links
                }
        else:
            page.search_match_wave_ids = set(
                page_question_wave_ids.get(page.id, set())
            )

    return matched_pages, relevance_scores

# Sortierung der Seiten
def sort_pages(pages, score_map, sort):

    if sort == "alpha":
        return sorted(
            pages,
            key=lambda page: (
                (page.pagename or "").lower(),
                page.id,
            ),
        )

    return sorted(
        pages,
        key=lambda page: (
            -score_map.get(page.id, 0.0),
            (page.pagename or "").lower(),
            page.id,
        ),
    )