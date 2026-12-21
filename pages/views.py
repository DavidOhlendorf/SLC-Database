# pages/views.py
import re
from django.conf import settings
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View
from django.views.generic import DetailView, UpdateView, TemplateView
from django.urls import reverse
from django.http import JsonResponse
from django.utils.http import url_has_allowed_host_and_scheme
from django.contrib import messages

from accounts.mixins import EditorRequiredMixin

from django.db import IntegrityError, transaction
from django.db.models import F, Prefetch, OuterRef, Exists, Max, prefetch_related_objects

from waves.models import Survey, WaveQuestion, Wave
from .models import WavePage, WavePageQuestion, WavePageWave, WavePageQml
from questions.models import Question, QuestionVariableWave, Keyword
from variables.models import Variable

from .forms import WavePageBaseForm, WavePageContentForm, PageQuestionLinkFormSet

from .services.pv_builder import PVContext, build_pv
from .services.page_sync import sync_wavequestions_for_page
from .services.page_cleanup import apply_question_removals_from_page

from search.services.pages import search_pages, sort_pages

from bookmarks.services import attach_bookmark_flags

# Session-Key für verwaiste Fragen-Review
ORPHAN_REVIEW_SESSION_KEY = "orphan_review"


# --------------------------------------------------------------------------
# ---- HILFSFUNKTIONEN------------------------------------------------------
# --------------------------------------------------------------------------

# Helper: Aktive Wave aus QuerySet bestimmen
def _get_active_wave_from_qs(request, waves_qs, *, default_first=True):
    """
    Bestimmt die aktive Wave über ?wave= aus einem QuerySet von Waves.
    - Wenn ?wave= ungültig oder nicht im QS: fallback auf first() (wenn default_first=True)
    - Gibt None zurück, wenn QS leer ist und default_first=False
    """
    wave_id = request.GET.get("wave")
    active_wave = None

    if wave_id:
        try:
            active_wave = waves_qs.filter(id=int(wave_id)).first()
        except (TypeError, ValueError):
            active_wave = None

    if active_wave is None and default_first:
        active_wave = waves_qs.first()

    return active_wave


# Helper: Frage-IDs aus POST-Daten extrahieren
def _extract_posted_question_ids(post_data, prefix="qfs"):
    ids = set()
    # Felder heißen z.B. qfs-0-question, qfs-1-question, ...
    pattern = re.compile(rf"^{re.escape(prefix)}-(\d+)-question$")
    for key, val in post_data.items():
        if pattern.match(key) and val:
            try:
                ids.add(int(val))
            except ValueError:
                pass
    return ids


# Helper: Formset für GET (Initial) oder für POST (bound)
def _build_question_formset_for_page(*, page, allowed_waves, method, post_data=None):
    """
    Baut das PageQuestionLinkFormSet entweder:
    - # GET: mit `initial` aus DB (WavePageQuestion + WavePageQuestion.waves)
    - POST: gebunden mit post_data (Formset validiert dann gegen allowed_waves)
    """
    allowed_waves = allowed_waves.order_by("cycle", "instrument", "id")

    # Basis: Fragen, die bereits auf der Seite sind
    wpq_qs = (
        WavePageQuestion.objects
        .filter(wave_page=page)
        .select_related("question")
        .prefetch_related(
            Prefetch(
                "waves",
                queryset=allowed_waves,
                to_attr="selected_waves",
            )
        )
        .order_by("sort_order", "id")
    )
    page_question_ids = {x.question_id for x in wpq_qs}


    # POST: gebundenes Formset
    if method == "POST":
        posted_ids = _extract_posted_question_ids(post_data, prefix="qfs")
        allowed_ids = page_question_ids | posted_ids

        allowed_questions = Question.objects.filter(id__in=allowed_ids)

        return PageQuestionLinkFormSet(
            post_data,
            prefix="qfs",
            form_kwargs={
                "allowed_waves": allowed_waves,
                "allowed_questions": allowed_questions,
            },
        )

        # GET: seitenbezogene Wave-Zuordnungen direkt aus WavePageQuestion.waves
    initial = [
        {
            "question": link.question,
            "waves": list(link.selected_waves),
            "sort_order": link.sort_order,
        }
        for link in wpq_qs
    ]

    allowed_questions = Question.objects.filter(id__in=page_question_ids)

    return PageQuestionLinkFormSet(
        prefix="qfs",
        initial=initial,
        form_kwargs={
            "allowed_waves": allowed_waves,
            "allowed_questions": allowed_questions,
        },
    )
# Helper: Sortierung eines gebundenen Formsets für die Anzeige nach gepostetem sort_order
def _sort_bound_question_formset_for_render(formset):
    """
    Sortiert ein gebundenes Frage-Formset für die Anzeige nach dem geposteten sort_order.
    Das ändert nur die Reihenfolge beim Rendern nach einem Validation Error,
    nicht die technische Formset-Indizierung.
    """
    def sort_key(form):
        cd = getattr(form, "cleaned_data", None) or {}

        # Gelöschte Formulare nach unten
        if formset.can_delete and formset._should_delete_form(form):
            return (2, 999999, form.prefix)

        q = cd.get("question")
        ws = cd.get("waves")
        sort_order = cd.get("sort_order")

        # Komplett leere Zeilen ebenfalls nach unten
        if not q and (not ws or len(ws) == 0):
            return (1, 999999, form.prefix)

        try:
            so = int(sort_order)
        except (TypeError, ValueError):
            so = 999999

        return (0, so, form.prefix)

    formset.forms.sort(key=sort_key)
    return formset

# --------------------------------------------------------------------------
# ---- VIEWS ---------------------------------------------------------------
# --------------------------------------------------------------------------

# ---- VIEW FÜR SEITENÜBERSICHT --------------------------------------------
class WavePageListView(View):
    template_name = "pages/list.html"
    results_per_page = 20

    def get(self, request, *args, **kwargs):
        q = (request.GET.get("q") or "").strip()

        wave_ids = [
            int(value)
            for value in request.GET.getlist("waves")
            if value.strip().isdigit()
        ]

        all_waves = Wave.objects.select_related("survey").order_by(
            F("survey__year").desc(nulls_last=True),
            "survey__name",
            "cycle",
            "instrument",
            "id",
        )
        selected_waves = list(
            all_waves.filter(id__in=wave_ids)
        )

        if q:
            # Mit Suchbegriff verwenden wir den bestehenden Seitensuchservice.
            matched_pages, score_map = search_pages(
                q=q,
                wave_ids=wave_ids,
            )
            default_sort = "relevance"

        else:
            # Ohne Suchbegriff dient die View als Seitenkatalog.
            pages_queryset = WavePage.objects.all()

            if wave_ids:
                pages_queryset = pages_queryset.filter(
                    waves__id__in=wave_ids
                )



            # Alle Wave-, Befragungs- und Modulinformationen für die Karten.
            all_wave_links = (
                WavePageWave.objects
                .select_related(
                    "wave__survey",
                    "module",
                )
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

            matched_pages = list(
                pages_queryset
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
                )
                .distinct()
            )

            score_map = {
                page.id: 0.0
                for page in matched_pages
            }

            # Das Karten-Partial verwendet diese Attribute auch im
            # Suchmodus. Im Katalogmodus gibt es aber keine Fragen,
            # durch die eine Seite gefunden wurde.
            for page in matched_pages:
                page.relevance = 0.0
                page.search_match_wave_ids = {
                    link.wave_id
                    for link in page.search_display_wave_links
                }

            default_sort = "alpha"

        sort = (
            request.GET.get("sort")
            or default_sort
        ).lower()

        if sort not in {"relevance", "alpha"}:
            sort = default_sort

        if not q:
            sort = "alpha"

        pages_sorted = sort_pages(
            pages=matched_pages,
            score_map=score_map,
            sort=sort,
        )

        paginator = Paginator(
            pages_sorted,
            self.results_per_page,
        )
        page_obj = paginator.get_page(
            request.GET.get("page")
        )

        if not q:
            catalog_question_links = (
                WavePageQuestion.objects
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
                catalog_question_links = (
                    catalog_question_links
                    .filter(waves__id__in=wave_ids)
                    .distinct()
                )

            prefetch_related_objects(
                page_obj.object_list,
                Prefetch(
                    "page_questions",
                    queryset=catalog_question_links,
                    to_attr="search_matching_question_links",
                ),
            )

        context = {
            "q": q,
            "sort": sort,
            "pages": page_obj.object_list,
            "pages_page": page_obj,
            "pages_count": len(pages_sorted),
            "all_waves": all_waves,
            "selected_waves": selected_waves,
            "selected_wave_ids": [
                wave.id
                for wave in selected_waves
            ],
            "show_relevance": settings.DEBUG and bool(q),
        }

        attach_bookmark_flags(
            request.user,
            pages=page_obj.object_list,
        )

        return render(
            request,
            self.template_name,
            context,
        )

    
# View zum Anzeigen einer Fragebogenseite
class WavePageDetailView(DetailView):
    model = WavePage
    template_name = "pages/detail.html"
    context_object_name = "page"
    
    @property
    def can_edit(self):
        return self.request.user.has_perm("accounts.can_edit_slc")

    def get_queryset(self):

        qs = (
            WavePage.objects
            .select_related("qml_file")
            .prefetch_related(
                "waves", 
                Prefetch(
                    "page_questions",
                    queryset=WavePageQuestion.objects.select_related("question").order_by("sort_order", "id"),
                ),
                "screenshots", 
            )
        )

        # Vollständigkeitsinfo ran hängen (nur für Editoren erforderlich)
        if self.can_edit:
            qs = qs.with_completeness()

        return qs
    



    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        page = self.object
        
        waves_qs = page.waves.all().order_by("cycle", "instrument", "id")

        # active wave aus ?wave=
        active_wave = _get_active_wave_from_qs(self.request, waves_qs, default_first=True)

        # Fragen auf der Seite (alle)
        page_questions_qs = (
            page.page_questions
            .select_related("question")
            .order_by("sort_order", "id")
        )

        # Falls eine Wave aktiv ist, nur Fragen anzeigen,
        # die auf genau dieser Seite für diese Wave aktiviert sind.
        if active_wave:
            page_questions_qs = page_questions_qs.filter(
                waves=active_wave
            )
        
        # Gib die Info mit, ob die Seite mit einer gesperrten Befragung verknüpft ist
        page_is_locked = waves_qs.filter(is_locked=True).exists()    

        question_ids = list(
            page_questions_qs.values_list("question_id", flat=True).distinct()
        )

        # Schlagwörter der Fragen auf dieser Seite
        # in der aktuell ausgewählten Befragungswelle
        ctx["page_keywords"] = (
            Keyword.objects
            .filter(questions__id__in=question_ids)
            .distinct()
            .order_by("name")
        )

        # locked-Flag setzen
        locked_question_ids = set()
        if question_ids:
            locked_question_ids = set(
                WaveQuestion.objects.filter(
                    question_id__in=question_ids,
                    wave__is_locked=True,
                ).values_list("question_id", flat=True)
            )

        for pq in page_questions_qs:
            pq.question_is_locked = pq.question_id in locked_question_ids


        if self.can_edit and question_ids:
            questions_by_id = {
                q.id: q
                for q in (
                    Question.objects
                    .filter(id__in=question_ids)
                    .with_completeness()
                    .only("id")
                )
            }
            
            for pq in page_questions_qs:
                q = questions_by_id.get(pq.question_id)
                pq.question_is_incomplete = bool(getattr(q, "is_incomplete", False))
        else:
            for pq in page_questions_qs:
                pq.question_is_incomplete = False

        # QML-Info mitgeben
        try:
            qml_file = page.qml_file
        except WavePageQml.DoesNotExist:
            qml_file = None


        ctx["waves"] = waves_qs
        ctx["active_wave"] = active_wave
        ctx["page_questions_filtered"] = page_questions_qs
        ctx["survey"] = active_wave.survey if active_wave and active_wave.survey_id else None 
        ctx["page_is_locked"] = page_is_locked
        ctx["page_is_bookmarked"] = page.bookmark_lists.filter(user=self.request.user).exists()
        ctx["edit_question_allowed_waves"] = waves_qs.filter(is_locked=False)
        
        ctx["has_qml"] = qml_file is not None

        ctx["has_page_header"] = any([
            page.page_heading,
            page.introduction,
        ])

        ctx["has_page_other_fields"] = any([
            page.visibility_conditions,
            page.answer_validations,
            page.correction_notes,
            page.forcing_variables,
            page.helper_variables,
            page.control_variables,
            page.formatting,
            page.page_programming_notes,
        ])

        return ctx
    
    

# View zum Anzeigen der QML-Informationen einer Seite
class WavePageQmlView(DetailView):
    model = WavePage
    template_name = "pages/qml_detail.html"
    context_object_name = "page"

    def get_queryset(self):
        return WavePage.objects.select_related("qml_file")

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        page = self.object

        try:
            qml_file = page.qml_file
        except WavePageQml.DoesNotExist:
            qml_file = None

        ctx["qml_file"] = qml_file

        return ctx
    


# View zur Antzeige der Bearbeitungsoberfläche einer Fragebogenseite
# Edit-Renderer: GET /pages/<pk>/edit/
# - rendert 2 Blöcke (Basis + Content/Formset)
class WavePageUpdateView(EditorRequiredMixin, TemplateView):

    template_name = "pages/page_form.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)

        pk = self.kwargs["pk"]
        page = WavePage.objects.get(pk=pk)

        allowed_waves = page.waves.all()

        # Gib die Info mit, ob die Seite mit einer gesperrten Befragung verknüpft ist
        # Deaktiviert aktuell den Löschen-Button im Template, wäre aber auch auf 
        # Bearebeitungslogik anwendbar, wenn das gewünscht wäre.
        ctx["delete_blocked"] = allowed_waves.filter(is_locked=True).exists()

        ctx["page"] = page
        ctx["base_form"] = WavePageBaseForm(instance=page)
        ctx["content_form"] = WavePageContentForm(instance=page)
        ctx["question_formset"] = _build_question_formset_for_page(
            page=page,
            allowed_waves=allowed_waves,
            method="GET",
        )

        # active wave aus ?wave= & survey mitgeben, damit zurück-Links funktionieren
        active_wave = _get_active_wave_from_qs(self.request, allowed_waves, default_first=True)

        ctx["active_wave"] = active_wave
        ctx["survey"] = active_wave.survey if active_wave else None

        return ctx


# View zum Speichern der Basisinformationen der Seite (Name und Befragungsgruppen)
# Basis speichern: POST /pages/<pk>/edit/base/
# - speichert nur pagename + waves
# - danach Redirect zurück auf /edit/
class WavePageBaseUpdateView(EditorRequiredMixin, UpdateView):
    model = WavePage
    form_class = WavePageBaseForm
    template_name = "pages/page_form.html"
    context_object_name = "page"

    def form_valid(self, form):
        page = self.get_object()

        # Welche Waves waren vorher mit der Page verknüpft?
        old_wave_ids = set(page.waves.values_list("id", flat=True))

        with transaction.atomic():
            self.object = form.save()
            page = self.object

            # Welche Waves sind jetzt verknüpft?
            new_wave_ids = set(page.waves.values_list("id", flat=True))

            removed_wave_ids = old_wave_ids - new_wave_ids

            if removed_wave_ids:
                page_question_ids = list(
                    page.page_questions.values_list("question_id", flat=True).distinct()
                )

                apply_question_removals_from_page(
                    page=page,
                    removed_question_ids=page_question_ids,
                    wave_ids=list(removed_wave_ids),
                    compute_orphans=False, 
                )

        messages.success(self.request, "Seitendaten (Name & Wellen) gespeichert.")
        url = reverse("pages:page-edit", kwargs={"pk": self.object.pk})
        wave = self.request.GET.get("wave")
        if wave:
            url = f"{url}?wave={wave}"
        return redirect(url)


    def form_invalid(self, form):
        page = self.get_object()
        allowed_waves = page.waves.all()

        ctx = {
            "page": page,
            "base_form": form,
            "content_form": WavePageContentForm(instance=page),
            "question_formset": _build_question_formset_for_page(
                page=page,
                allowed_waves=allowed_waves,
                method="GET",
            ),
        }

        # active wave aus ?wave=
        active_wave = _get_active_wave_from_qs(self.request, allowed_waves, default_first=True)
        ctx["active_wave"] = active_wave
        ctx["survey"] = active_wave.survey if active_wave else None

        return render(self.request, self.template_name, ctx)



# View zum Speichern der Seiteninhalte und Fragen
# Content + Fragen speichern: POST /pages/<pk>/edit/content/
# - speichert nur Zusatzfelder
# - validiert/speichert Formset
# - synced WavePageQuestion & WaveQuestion
# - Redirect zurück auf /edit/
class WavePageContentUpdateView(EditorRequiredMixin, UpdateView):
    model = WavePage
    form_class = WavePageContentForm
    template_name = "pages/page_form.html"
    context_object_name = "page"

    def form_valid(self, form):
        page = self.get_object()

        allowed_waves = page.waves.all().order_by("cycle", "instrument", "id")

        question_formset = _build_question_formset_for_page(
            page=page,
            allowed_waves=allowed_waves,
            method="POST",
            post_data=self.request.POST,
        )

        if not question_formset.is_valid():
            _sort_bound_question_formset_for_render(question_formset)
            ctx = {
                "page": page,
                "base_form": WavePageBaseForm(instance=page),
                "content_form": form,
                "question_formset": question_formset,
            }

            # active wave aus ?wave=
            active_wave = _get_active_wave_from_qs(self.request, allowed_waves, default_first=True)
            ctx["active_wave"] = active_wave
            ctx["survey"] = active_wave.survey if active_wave else None

            return render(self.request, self.template_name, ctx)

        orphan_qids = []

        with transaction.atomic():
            self.object = form.save()
            page = self.object

            ordered_forms = []
            selected_waves_by_qid = {}

            for f in question_formset.forms:
                if question_formset.can_delete and question_formset._should_delete_form(f):
                    continue

                cd = getattr(f, "cleaned_data", None) or {}
                q = cd.get("question")
                ws = cd.get("waves")
                sort_order = cd.get("sort_order")

                # Leere Extra-Zeilen ignorieren
                if not q and (not ws or len(ws) == 0):
                    continue

                ordered_forms.append({
                    "question": q,
                    "waves": ws,
                    "sort_order": sort_order or 0,
                })

            # Reihenfolge aus dem versteckten Feld übernehmen
            ordered_forms.sort(key=lambda x: (x["sort_order"], x["question"].id))

            desired_question_ids_in_order = []

            for item in ordered_forms:
                qid = item["question"].id

                if qid not in desired_question_ids_in_order:
                    desired_question_ids_in_order.append(qid)

                selected_waves_by_qid[qid] = set(w.id for w in item["waves"])

            desired_question_ids = set(desired_question_ids_in_order)

            # 3) WavePageQuestion sync (Page ↔ Question)
            existing_links = {
                link.question_id: link
                for link in WavePageQuestion.objects.filter(wave_page=page)
            }

            existing_ids = set(existing_links.keys())

            to_delete = existing_ids - desired_question_ids
            removed_qids = list(to_delete)

            if to_delete:
                WavePageQuestion.objects.filter(
                    wave_page=page,
                    question_id__in=to_delete
                ).delete()

                cleanup_result = apply_question_removals_from_page(
                    page=page,
                    removed_question_ids=removed_qids,
                    wave_ids=list(page.waves.values_list("id", flat=True)),
                )

                orphan_qids = list(set(orphan_qids) | set(cleanup_result.orphan_question_ids))

            new_links = []
            links_to_update = []

            for position, qid in enumerate(desired_question_ids_in_order, start=1):
                if qid in existing_links:
                    link = existing_links[qid]
                    if link.sort_order != position:
                        link.sort_order = position
                        links_to_update.append(link)
                else:
                    new_links.append(
                        WavePageQuestion(
                            wave_page=page,
                            question_id=qid,
                            sort_order=position,
                        )
                    )

            if new_links:
                WavePageQuestion.objects.bulk_create(new_links)

            if links_to_update:
                WavePageQuestion.objects.bulk_update(links_to_update, ["sort_order"])

            # 4) WaveQuestion sync (Wave ↔ Question)
            allowed_wave_ids = set(page.waves.values_list("id", flat=True))
            sync_wavequestions_for_page(
                page=page,
                selected_waves_by_qid=selected_waves_by_qid,
                allowed_wave_ids=allowed_wave_ids,
            )

        if orphan_qids:
            return_url = reverse("pages:page-edit", kwargs={"pk": page.pk})
            wave = self.request.GET.get("wave")
            if wave:
                return_url = f"{return_url}?wave={wave}"

            self.request.session[ORPHAN_REVIEW_SESSION_KEY] = {
                "question_ids": orphan_qids,
                "return_url": return_url,
            }
            return redirect(reverse("pages:orphan_questions_review"))


        messages.success(self.request, "Seiteninhalte gespeichert.")
        url = reverse("pages:page-edit", kwargs={"pk": page.pk})
        wave = self.request.GET.get("wave")
        if wave:
            url = f"{url}?wave={wave}"
        return redirect(url)

    def form_invalid(self, form):
        page = self.get_object()
        allowed_waves = page.waves.all()

        ctx = {
            "page": page,
            "base_form": WavePageBaseForm(instance=page),
            "content_form": form,
            "question_formset": _build_question_formset_for_page(
                page=page,
                allowed_waves=allowed_waves,
                method="GET",
            ),
        }

        # active wave aus ?wave=
        active_wave = _get_active_wave_from_qs(self.request, allowed_waves, default_first=True)
        ctx["active_wave"] = active_wave
        ctx["survey"] = active_wave.survey if active_wave else None

        return render(self.request, self.template_name, ctx)
    

# View zum Löschen einer Fragebogenseite
class WavePageDeleteView(EditorRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk, *args, **kwargs):
        page = get_object_or_404(WavePage, pk=pk)

        # Schritt 1: Sperrlogik
        if page.waves.filter(is_locked=True).exists():
            messages.error(
                request,
                "Diese Seite kann nicht gelöscht werden, weil sie mit einer abgeschlossenen Befragung verknüpft ist."
            )
            url = reverse("pages:page-edit", kwargs={"pk": page.pk})
            wave = request.GET.get("wave")
            if wave:
                url = f"{url}?wave={wave}"
            return redirect(url)
        

        # Schritt 2: Rückweg bestimmen
        # Redirect-Ziel vorab bestimmen (nach delete ist M2M weg)
        wave_id = request.GET.get("wave")
        active_wave = page.waves.filter(pk=wave_id).select_related("survey").first() if wave_id else None
        if active_wave is None:
            active_wave = page.waves.select_related("survey").first()


        # return_url vorab festlegen (für Orphan-Review)
        if active_wave and active_wave.survey:
            return_url = reverse("waves:survey_detail", kwargs={"survey_name": active_wave.survey.name})
            return_url = f"{return_url}?wave={active_wave.id}"
        else:
            return_url = reverse("waves:survey_list")


        # Schritt 3: WaveQuestion-Cleanup & Seite löschen
        # Fragen, die auf der Seite waren, werden aus der Befragung entfernt, sofern sie auf keiner anderen Seite in der Befragung mehr vorkommen.
        cleanup_result = None
        with transaction.atomic():
            wave_ids = list(page.waves.values_list("id", flat=True))
            question_ids = list(page.page_questions.values_list("question_id", flat=True).distinct())

            page_name = page.pagename

            cleanup_result = apply_question_removals_from_page(
                page=page,
                removed_question_ids=question_ids,
                wave_ids=wave_ids,
            )

            page.delete()


        #  Schritt 4: nach der Transaktion: Frage-Orphans bestimmen
        if cleanup_result and cleanup_result.orphan_question_ids:
            request.session[ORPHAN_REVIEW_SESSION_KEY] = {
                "question_ids": cleanup_result.orphan_question_ids,
                "return_url": return_url,
            }
            return redirect(reverse("pages:orphan_questions_review"))


        # Erfolgsmeldung
        messages.success(
            request,
            f"Seite '{page_name}' wurde gelöscht."
        )


        # Redirect: zurück zur Survey-Detailansicht, falls möglich
        return redirect(return_url)
    


# View zur Überprüfung verwaister Fragen
class OrphanQuestionsReviewView(EditorRequiredMixin, View):
    template_name = "pages/orphan_questions_review.html"
    http_method_names = ["get", "post"]

    def get(self, request, *args, **kwargs):
        payload = request.session.get(ORPHAN_REVIEW_SESSION_KEY)
        if not payload:
            messages.info(request, "Keine verwaisten Fragen zur Bereinigung vorhanden.")
            return redirect("waves:survey_list")

        qids = payload.get("question_ids", [])
        return_url = payload.get("return_url", "")

        questions = (
            Question.objects
            .filter(id__in=qids)
            .only("id", "questiontext")
            .order_by("id")
        )

        return render(request, self.template_name, {
            "questions": questions,
            "return_url": return_url,
        })

    def post(self, request, *args, **kwargs):
        payload = request.session.get(ORPHAN_REVIEW_SESSION_KEY)
        if not payload:
            messages.info(request, "Keine verwaisten Fragen zur Bereinigung vorhanden.")
            return redirect("waves:survey_list")

        action = request.POST.get("action")  # "delete" | "keep"
        qids = payload.get("question_ids", [])
        return_url = payload.get("return_url", "")

        # Return-URL absichern
        if return_url and not url_has_allowed_host_and_scheme(return_url, allowed_hosts={request.get_host()}):
            return_url = ""

        if action == "delete":
            num_deleted, _ = Question.objects.filter(id__in=qids).delete()
            messages.success(request, f"{num_deleted} verwaiste Frage(n) wurden gelöscht.")
        else:
            messages.info(request, f"{len(qids)} verwaiste Frage(n) wurden behalten.")

        request.session.pop(ORPHAN_REVIEW_SESSION_KEY, None)
        return redirect(return_url or "waves:survey_list")


# View zum Anzeigen der PV einer Seite (für Zofar)
class WavePagePVView(EditorRequiredMixin, DetailView):
    model = WavePage
    template_name = "pages/pv.html"
    context_object_name = "page"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        page = self.object

        # active_wave 
        wave_id = self.request.GET.get("wave")
        active_wave = None
        if wave_id:
            try:
                active_wave = Wave.objects.get(pk=int(wave_id))
            except (ValueError, Wave.DoesNotExist):
                active_wave = None

        # Fragen der Seite
        links = (
            page.page_questions
            .select_related("question")
            .order_by("sort_order", "id")
        )

        # Wenn eine Wave ausgewählt ist, nur Fragen berücksichtigen,
        # die auf genau dieser Seite für diese Wave aktiviert sind.
        if active_wave:
            links = links.filter(waves=active_wave)

        questions = [link.question for link in links]
        q_ids = [q.id for q in questions]

        # Variablen der Fragen, jede Frage bekommt einen Key (auch wenn leer)
        vars_by_qid = {q.id: [] for q in questions}

        if q_ids:
            qvw_qs = QuestionVariableWave.objects.filter(question_id__in=q_ids)
    
            if active_wave:
                qvw_qs = qvw_qs.filter(wave=active_wave)
         
      
            for qid, varname in (
                qvw_qs.values_list("question_id", "variable__varname")
                .distinct()
                .order_by("question_id", "variable__varname")
            ):
                vars_by_qid[qid].append(varname)

        pv_text = build_pv(PVContext(
            page=page,
            questions=questions,
            vars_by_qid=vars_by_qid,
            active_wave=active_wave,
        ))

        ctx["active_wave"] = active_wave
        ctx["pv_text"] = pv_text
        return ctx


# API-View: Liste der Surveys für Modal zum Duplizieren von Seiten
class SurveyListApiView(EditorRequiredMixin, View):
    http_method_names = ["get"]

    def get(self, request, *args, **kwargs):
        unlocked_waves = Wave.objects.filter(
            survey_id=OuterRef("pk"),
            is_locked=False,
        )

        surveys = (
            Survey.objects
            .annotate(has_unlocked_waves=Exists(unlocked_waves))
            .filter(has_unlocked_waves=True)
            .order_by("-year", "name")
        )

        data = [{"id": s.id, "name": s.name, "year": s.year} for s in surveys]
        return JsonResponse({"surveys": data})


# API-View: Befragungsgruppen zu einem Survey für Modal zum Duplizieren von Seiten
class WavesBySurveyApiView(EditorRequiredMixin, View):
    http_method_names = ["get"]

    def get(self, request, survey_id, *args, **kwargs):
        waves = (
            Wave.objects
            .filter(survey_id=survey_id)
            .order_by("cycle", "instrument", "id")
        )
        data = [
            {
                "id": w.id,
                "label": f"{w.cycle} – {w.instrument}",
                "is_locked": bool(w.is_locked),
            }
            for w in waves
        ]
        return JsonResponse({"waves": data})


# API-View: Live-Prüfung, ob ein Seitenname in einem Survey schon existiert
class CheckPageNameApiView(EditorRequiredMixin, View):
    http_method_names = ["get"]

    def get(self, request, *args, **kwargs):
        survey_id = request.GET.get("survey_id")
        pagename = (request.GET.get("pagename") or "").strip()

        if not survey_id or not pagename:
            return JsonResponse({"ok": False, "reason": "Fehlende Parameter."}, status=400)

        # Name darf im Ziel-Survey nicht schon existieren
        # (konkret: existiert eine Seite mit diesem Namen, die an irgendeiner Gruppe dieses Surveys hängt?)
        exists = (
            WavePage.objects
            .filter(pagename=pagename, waves__survey_id=survey_id)
            .distinct()
            .exists()
        )
        return JsonResponse({"ok": not exists})


# View zum Duplizieren einer Seite in andere Befragungen
class WavePageCopyView(EditorRequiredMixin, View):
    http_method_names = ["post"]

    @transaction.atomic
    def post(self, request, pk, *args, **kwargs):
        source_page = get_object_or_404(WavePage, pk=pk)


        # --- Nutzereingaben lesen
        target_survey_id = request.POST.get("target_survey_id")
        target_wave_ids = request.POST.getlist("target_wave_ids")
        new_pagename = (request.POST.get("new_pagename") or "").strip()

        include_questions = request.POST.get("include_questions") == "1"
        include_variables = request.POST.get("include_variables") == "1"

        if include_variables and not include_questions:
            include_variables = False


        # --- Validierung
        def err(msg, status=400):
            return JsonResponse({"ok": False, "error": msg}, status=status)
        
        if not target_survey_id:
            return err("Bitte eine Ziel-Befragung auswählen.")
        if not target_wave_ids:
            return err("Bitte mindestens eine Gruppe auswählen.")
        if not new_pagename:
            return err("Bitte einen neuen Seitennamen angeben.")

        # target-Befragungsgruppen sauber bestimmen (Gruppe muss zum ausgewählten Survey gehören)
        # (IDs normalisieren, damit count/vergleich stabil bleibt)
        try:
            target_wave_ids_int = sorted({int(x) for x in target_wave_ids})
        except ValueError:
            return err("Ungültige Gruppenauswahl.")

        target_waves_qs = Wave.objects.filter(id__in=target_wave_ids_int, survey_id=target_survey_id)
        target_waves = list(target_waves_qs.order_by("cycle", "instrument", "id"))

        if len(target_waves) != len(target_wave_ids_int):
            return err("Ungültige Gruppen (gehören nicht zur gewählten Befragung).")

        if any(w.is_locked for w in target_waves):
            return err("Mindestens eine ausgewählte Gruppe ist gesperrt. Kopieren nicht möglich.", status=403)

        name_exists = (
            WavePage.objects
            .filter(pagename=new_pagename, waves__survey_id=target_survey_id)
            .distinct()
            .exists()
        )
        if name_exists:
            return err("Dieser Seitenname existiert in der Ziel-Befragung bereits.")
        


        # --- 1) Seite duplizieren (Inhalte kopieren)
        new_page = WavePage.objects.create(
            pagename=new_pagename,
            questionnaire_part=source_page.questionnaire_part,
            page_heading=source_page.page_heading,
            introduction=source_page.introduction,
            transition_control=source_page.transition_control,
            visibility_conditions=source_page.visibility_conditions,
            answer_validations=source_page.answer_validations,
            correction_notes=source_page.correction_notes,
            forcing_variables=source_page.forcing_variables,
            helper_variables=source_page.helper_variables,
            control_variables=source_page.control_variables,
            formatting=source_page.formatting,
            transitions=source_page.transitions,
            page_programming_notes=source_page.page_programming_notes,
        )

        try:
            with transaction.atomic():
                for w in target_waves:
                    next_pos = (WavePageWave.objects.filter(wave=w).aggregate(m=Max("sort_order"))["m"] or 0) + 1
                    WavePageWave.objects.create(wave=w, page=new_page, sort_order=next_pos)
                    
        except IntegrityError:
            return err(
            "Kopieren nicht möglich: Ziel verletzt Datenbank-Regeln "
            "(Seitenname im Survey bereits vorhanden oder Survey-Zuordnung nicht eindeutig)."
            )
        
        # Bestimme alle Fragen auf der Quell-Seite
        source_page_links = []
        qids: list[int] = []

        if include_questions or include_variables:
            source_page_links = list(
                WavePageQuestion.objects
                .filter(wave_page=source_page)
                .order_by("sort_order", "id")
            )
            qids = [link.question_id for link in source_page_links]

        # aktuell: ohne Fragen auch keine Vars
        # --> evtl. später anpassen, wenn es technische Vars auf Seiten geben sollte, die unabhängig von Fragen sind
        if not qids:
            include_variables = False



        # --- 2) Fragen übernehmen
        if include_questions:

            # 2a) Fragen auf der neuen Seite anlegen
            new_page_links = [
                WavePageQuestion(
                    wave_page=new_page,
                    question_id=link.question_id,
                    sort_order=link.sort_order,
                )
                for link in source_page_links
            ]

            WavePageQuestion.objects.bulk_create(new_page_links)

            # 2b) Seitenbezogene Wave-Zuordnung setzen
            #
            # Beim Seitenkopieren gelten – wie bisher – alle übernommenen Fragen
            # für alle vom Nutzer ausgewählten Ziel-Waves.
            page_question_wave_through = (
                WavePageQuestion
                ._meta
                .get_field("waves")
                .remote_field
                .through
            )

            page_question_wave_through.objects.bulk_create(
                [
                    page_question_wave_through(
                        wavepagequestion_id=page_link.id,
                        wave_id=wave.id,
                    )
                    for page_link in new_page_links
                    for wave in target_waves
                ],
                ignore_conflicts=True,
            )

            # 2c) Globale Frage↔Wave-Zuordnung weiterhin pflegen
            WaveQuestion.objects.bulk_create(
                [
                    WaveQuestion(
                        wave_id=wave.id,
                        question_id=qid,
                    )
                    for wave in target_waves
                    for qid in qids
                ],
                ignore_conflicts=True,
            )


        # --- 3) Variablen übernehmen
        # Quell-Survey bestimmen. Es werden nur Variablen kopiert, die im Quell-Survey an den Seitenfragen hängen.
        if include_variables:

            source_survey_ids = list(
                source_page.waves.values_list("survey_id", flat=True).distinct()
            )
        
            if not source_survey_ids:
                return err("Quelle konnte nicht bestimmt werden (Seite hat keine Waves).")
            if len(source_survey_ids) > 1:
                return err("Quelle ist nicht eindeutig (Seite hängt an mehreren Befragungen).")
            source_survey_id = source_survey_ids[0]

            # Alle Gruppen des Quell-Surveys bestimmen
            source_wave_ids = list(
                Wave.objects.filter(survey_id=source_survey_id).values_list("id", flat=True)
            )

            # Alle (question, variable)-Paare, die irgendwo im Quell-Survey an den Seitenfragen hängen
            qv_pairs = list(
                QuestionVariableWave.objects.filter(
                    question_id__in=qids,
                    wave_id__in=source_wave_ids
                )
                .values_list("question_id", "variable_id")
                .distinct()
            )

            if qv_pairs:
                target_wave_ids_for_pairs = [w.id for w in target_waves]

                # 3a) Triaden für alle Ziel-Waves setzen
                qvw_rows = [
                    QuestionVariableWave(question_id=qid, variable_id=vid, wave_id=wid)
                    for (qid, vid) in qv_pairs
                    for wid in target_wave_ids_for_pairs
                ]
                QuestionVariableWave.objects.bulk_create(qvw_rows, ignore_conflicts=True)

                # 3b) Direktes Variable↔Wave M2M setzen
                var_ids = sorted({vid for (_, vid) in qv_pairs})

                through = Variable.waves.through
                m2m_rows = [
                    through(variable_id=vid, wave_id=wid)
                    for vid in var_ids
                    for wid in target_wave_ids_for_pairs
                ]
                through.objects.bulk_create(m2m_rows, ignore_conflicts=True)

        
        return JsonResponse({"ok": True, "new_page_id": new_page.pk})
