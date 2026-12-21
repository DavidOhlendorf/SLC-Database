# variables/views.py

from django.conf import settings
from django.core.paginator import Paginator
from django.core.exceptions import ValidationError

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.utils.http import url_has_allowed_host_and_scheme
from django.http import JsonResponse, request

from accounts.mixins import EditorRequiredMixin

from django.views import View
from django.views.generic import DetailView
from django.views.generic.edit import UpdateView
from django.views.decorators.http import require_GET, require_POST

from waves.models import Wave, WaveQuestion

from .models import Variable, QuestionVariableWave, ValLab
from questions.models import Question, Keyword
from django.db.models import Prefetch, Q, F, Count, Exists, OuterRef, Func, IntegerField
from django.db import transaction

from .forms import VariableForm, ValLabForm, ValLabDeleteForm

from .versioning import parse_variable_name, variable_family_sort_key, VariableNameSchemaError

from search.services.variables import (
    attach_variable_keywords,
    build_variable_groups,
    search_variables,
    sort_variable_groups 
)

from .vallab_service import ValLabError, create_vallab, update_vallab, delete_vallab  

from bookmarks.services import attach_bookmark_flags




# ---- VIEWS -----------------------------------------

# ---- VIEW FÜR VARIABLENLISTE -----------------------------------------
class VariableListView(View):
    template_name = "variables/list.html"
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
            # Mit Suchbegriff wird der
            # Suchservice der globalen Variablensuche verwendet.
            matched_variables, score_map = search_variables(
                q=q,
                wave_ids=wave_ids,
            )
            default_sort = "relevance"

        else:
            # Ohne Suchbegriff dient die Seite als Variablenkatalog.
            variables_queryset = Variable.objects.all()

            if wave_ids:
                variables_queryset = variables_queryset.filter(
                    waves__id__in=wave_ids
                )

            matched_variables = list(
                variables_queryset
                .only(
                    "id",
                    "varname",
                    "varlab",
                )
                .distinct()
            )

            score_map = {
                variable.id: 0.0
                for variable in matched_variables
            }

            default_sort = "alpha"

        sort = (
            request.GET.get("sort")
            or default_sort
        ).lower()

        if sort not in {"relevance", "alpha"}:
            sort = default_sort

        # Ohne Suchbegriff existiert keine Relevanzsortierung.
        if not q:
            sort = "alpha"

        variable_groups = build_variable_groups(
            matched_variables=matched_variables,
            score_map=score_map,
            wave_ids=wave_ids,
        )

        variable_groups = sort_variable_groups(
            variable_groups,
            sort,
        )

        # Anzahl aller konkreten Variablen in den angezeigten Familien.
        variables_in_results_count = sum(
            len(group["variables"])
            for group in variable_groups
        )

        paginator = Paginator(
            variable_groups,
            self.results_per_page,
        )
        page_obj = paginator.get_page(
            request.GET.get("page")
        )

        # Schlagwörter der aktuellen Ergebnisseite laden
        attach_variable_keywords(
            variable_groups=page_obj.object_list,
            wave_ids=wave_ids,
        )

        context = {
            "q": q,
            "sort": sort,
            "variables": page_obj.object_list,
            "variables_page": page_obj,
            "variables_count": len(variable_groups),
            "variables_in_results_count": variables_in_results_count,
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
            variable_groups=page_obj.object_list,
        )

        return render(
            request,
            self.template_name,
            context,
        )




# ----- Detail-View für die Anzeige einer Variable -----------------
class VariableDetail(DetailView):
    model = Variable
    template_name = "variables/detail.html"
    context_object_name = "variable"

    @property
    def can_edit(self):
        return self.request.user.has_perm("accounts.can_edit_slc")

    def get_queryset(self):
        wave_queryset = Wave.objects.select_related("survey").order_by(
            F("survey__year").desc(nulls_last=True),
            F("start_date").desc(nulls_last=True),
            "cycle",
            "instrument",
            "id",
        )

        qs = (
            Variable.objects
            .select_related("vallab")
            .prefetch_related(
                Prefetch(
                    "waves",
                    queryset=wave_queryset,
                ),
                Prefetch(
                    "question_variable_wave_links",
                    queryset=(
                        QuestionVariableWave.objects
                        .select_related(
                            "question",
                            "wave",
                            "wave__survey",
                        )
                        .order_by(
                            "question_id",
                            F("wave__survey__year").desc(nulls_last=True),
                            F("wave__start_date").desc(nulls_last=True),
                            "wave__cycle",
                            "wave__instrument",
                            "wave_id",
                        )
                    ),
                ),
            )
        )

        # Vollständigkeit nur für Editoren
        if self.can_edit:
            qs = qs.with_completeness()

        return qs
    
    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        variable = self.object

        links = list(
            variable.question_variable_wave_links.all()
        )
        direct_waves = list(variable.waves.all())


        # ---------------------------------------------------------
        # Variablenfamilie
        # ---------------------------------------------------------

        family_key = None
        family_variables = []

        try:
            parsed_variable = parse_variable_name(
                variable.varname
            )
            family_key = parsed_variable.family_key

            family_candidates = Variable.objects.filter(
                Q(varname__iexact=family_key)
                | Q(varname__istartswith=f"{family_key}_")
            ).only(
                "id",
                "varname",
                "varlab",
            )

            for candidate in family_candidates:
                try:
                    parsed_candidate = parse_variable_name(
                        candidate.varname
                    )
                except VariableNameSchemaError:
                    continue

                # Ein bloß ähnlicher Präfix reicht nicht aus.
                if parsed_candidate.family_key == family_key:
                    family_variables.append(candidate)

            family_variables.sort(
                key=lambda candidate: (
                    variable_family_sort_key(candidate.varname),
                    candidate.id,
                )
            )

        except VariableNameSchemaError:
            # Historische Variablennamen außerhalb des Schemas
            # bleiben nutzbar, erhalten aber keine
            # abgeleitete Familiennavigation.
            pass


        # ---------------------------------------------------------
        # Zugehörige Fragen
        # ---------------------------------------------------------

        question_ids = {
            link.question_id
            for link in links
        }

        # Schlagwörter der mit dieser Variable
        # verknüpften Fragen
        ctx["variable_keywords"] = (
            Keyword.objects
            .filter(questions__id__in=question_ids)
            .distinct()
            .order_by("name")
        )

        questions_qs = (
            Question.objects
            .filter(id__in=question_ids)
            .order_by("id")
        )

        if self.can_edit:
            questions_qs = questions_qs.with_completeness()

        questions = list(questions_qs)


        # ---------------------------------------------------------
        # Gesperrte Fragen
        # ---------------------------------------------------------

        locked_question_ids = set()

        if self.can_edit and question_ids:
            locked_question_ids = set(
                WaveQuestion.objects.filter(
                    question_id__in=question_ids,
                    wave__is_locked=True,
                ).values_list(
                    "question_id",
                    flat=True,
                )
            )


        # ---------------------------------------------------------
        # Verwendungskontext:
        # Frage -> konkrete Befragungen
        # ---------------------------------------------------------

        wave_maps_by_qid = {}

        for link in links:
            wave_maps_by_qid.setdefault(
                link.question_id,
                {},
            )[link.wave_id] = link.wave

        waves_by_qid = {
            question_id: list(wave_map.values())
            for question_id, wave_map
            in wave_maps_by_qid.items()
        }

        question_contexts = [
            {
                "question": question,
                "waves": waves_by_qid.get(
                    question.id,
                    [],
                ),
                "is_locked": (
                    question.id in locked_question_ids
                ),
            }
            for question in questions
        ]


        # ---------------------------------------------------------
        # Wellen ohne konkrete Fragenzuordnung
        # ---------------------------------------------------------

        used_wave_ids = {
            link.wave_id
            for link in links
        }

        unassigned_waves = [
            wave
            for wave in direct_waves
            if wave.id not in used_wave_ids
        ]


        # ---------------------------------------------------------
        # Sperrstatus der Variable
        # ---------------------------------------------------------

        locked_via_triad = (
            QuestionVariableWave.objects
            .filter(
                variable=variable,
                wave__is_locked=True,
            )
            .exists()
        )

        locked_via_m2m = (
            variable.waves
            .filter(is_locked=True)
            .exists()
        )


        # ---------------------------------------------------------
        # Value-Label
        # ---------------------------------------------------------

        vallab = variable.vallab

        vallab_values = (
            sorted(
                vallab.values,
                key=lambda item: item.get("order", 0),
            )
            if (
                vallab
                and isinstance(vallab.values, list)
            )
            else []
        )


        # ---------------------------------------------------------
        # Eigenschaften
        # ---------------------------------------------------------

        flags = [
            {
                "key": "ver",
                "label": "Versioniert",
                "active": variable.ver,
                "reason": variable.reason_ver,
            },
            {
                "key": "gen",
                "label": "Generiert",
                "active": variable.gen,
                "reason": variable.reason_gen,
            },
            {
                "key": "plausi",
                "label": "Plausibilisiert",
                "active": variable.plausi,
                "reason": variable.reason_plausi,
            },
            {
                "key": "flag",
                "label": "Flag",
                "active": variable.flag,
                "reason": variable.reason_flag,
            },
        ]

        flags_active = [
            flag
            for flag in flags
            if flag["active"]
        ]


        # ---------------------------------------------------------
        # Rücksprung-URL
        # ---------------------------------------------------------

        back = self.request.GET.get("back")

        if back and not url_has_allowed_host_and_scheme(
            back,
            allowed_hosts={self.request.get_host()},
            require_https=self.request.is_secure(),
        ):
            back = None

        back_url = (
            back
            or self.request.META.get("HTTP_REFERER")
            or reverse("search:search_landing")
        )


        # ---------------------------------------------------------
        # Kontext
        # ---------------------------------------------------------

        ctx["family_key"] = family_key
        ctx["family_variables"] = family_variables
        ctx["show_family_navigation"] = (
            len(family_variables) > 1
        )

        ctx["question_contexts"] = question_contexts
        ctx["unassigned_waves"] = unassigned_waves

        ctx["vallab_values"] = vallab_values
        ctx["flags_active"] = flags_active
        ctx["has_properties"] = bool(
            flags_active
            or variable.is_technical
            or variable.comment
        )

        ctx["variable_is_locked"] = (
            locked_via_triad
            or locked_via_m2m
        )

        ctx["variable_is_bookmarked"] = variable.bookmark_lists.filter(
            user=self.request.user
        ).exists()

        ctx["back_url"] = back_url

        return ctx


# View für das Erstellen und Bearbeiten von Variablen
class VariableUpdateView(EditorRequiredMixin, UpdateView):
    model = Variable
    form_class = VariableForm
    template_name = "variables/variable_form.html"
    context_object_name = "variable"


    # dispatch-Methode überschreiben, um Sperre bei locked Waves zu implementieren
    def dispatch(self, request, *args, **kwargs):
        self.object = self.get_object()

        locked_via_triad = QuestionVariableWave.objects.filter(
            variable=self.object,
            wave__is_locked=True,
        ).exists()

        locked_via_m2m = self.object.waves.filter(is_locked=True).exists()

        if locked_via_triad or locked_via_m2m:
            messages.error(
                request,
                "Diese Variable ist Teil einer abgeschlossenen Befragung und kann hier nicht bearbeitet werden."
            )
            return redirect(reverse("variables:variable_detail", kwargs={"pk": self.object.pk}))

        return super().dispatch(request, *args, **kwargs)

    def get_initial(self):
        initial = super().get_initial()

        vallab = self.object.vallab

        initial["vallab_source_id"] = (
            vallab.pk if vallab else None
        )

        initial["vallab_source_updated_at"] = (
            vallab.updated_at.isoformat()
            if vallab else ""
        )

        return initial

    # Erweiterung des Formulars um Daten-Attribute für die JS-Validierung
    def get_form(self, form_class=None):
        form = super().get_form(form_class)
        form.fields["varname"].widget.attrs.update({
            "data-check-url": reverse("variables:variable_varname_check"),
            "data-initial-value": (self.object.varname or ""),
        })
        return form

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)

        ctx["back_url"] = self.request.GET.get("back", "")
        ctx["varname_check_url"] = reverse(
            "variables:variable_varname_check"
        )
        ctx["can_delete"] = not QuestionVariableWave.objects.filter(
            variable=self.object,
            wave__is_locked=True,
        ).exists()

        # Informationen zum Wertelabelcontainer
        vallab = self.object.vallab

        ctx["vallab"] = vallab
        ctx["vallab_is_locked"] = (
            vallab.is_locked if vallab else False
        )
        ctx["vallab_usage_count"] = (
            vallab.variables.count() if vallab else 0
        )
        ctx["vallab_value_count"] = (
            len(vallab.values or []) if vallab else 0
        )
        ctx["vallab_preview"] = (
            vallab.values_sorted[:10] if vallab else []
        )

        # Vorgemerkte Containerzuordnung nach einem
        # Validierungsfehler wiederherstellen
        ctx["vallab_target_preview"] = None

        form = ctx["form"]

        if form.is_bound and form["vallab_action"].value() == "select":

            try:
                selected_id = form.fields["vallab_target_id"].clean(
                    form["vallab_target_id"].value()
                )
            except ValidationError:
                selected_id = None

            if selected_id:

                selected = ValLab.objects.filter(
                    pk=selected_id
                ).first()

                if selected:

                    values = selected.values_sorted

                    ctx["vallab_target_preview"] = {
                        "id": selected.pk,
                        "vallabname": selected.vallabname,
                        "locked": selected.is_locked,
                        "usage_count": selected.variables.count(),
                        "value_count": len(values),
                        "values": values[:10],
                    }

        return ctx

    def form_valid(self, form):

        action = form.cleaned_data["vallab_action"]

        name = form.cleaned_data.get("vallab_name")
        values = form.cleaned_data.get("vallab_values")

        selected_id = form.cleaned_data.get("vallab_target_id")

        source_id = form.cleaned_data.get("vallab_source_id")

        source_updated_at = form.cleaned_data.get(
            "vallab_source_updated_at"
        )

        try:

            with transaction.atomic():

                # 1. Aktuellen Stand der Variable abrufen
                current_variable = get_object_or_404(
                    Variable.objects.select_for_update(),
                    pk=self.object.pk,
                )


                # 2. Sperrstatus der Variable erneut prüfen
                variable_is_locked = (
                    current_variable.waves.filter(
                        is_locked=True
                    ).exists()
                    or QuestionVariableWave.objects.filter(
                        variable=current_variable,
                        wave__is_locked=True,
                    ).exists()
                )

                if variable_is_locked:

                    form.add_error(
                        "vallab_action",
                        "Diese Variable gehört inzwischen zu "
                        "einer abgeschlossenen Befragung."
                    )

                    return self.form_invalid(form)


                # 3. Zwischenzeitliche Änderung der
                #    Containerzuordnung prüfen
                if action != "keep":

                    if source_id != current_variable.vallab_id:

                        form.add_error(
                            "vallab_action",
                            "Die Containerzuordnung wurde "
                            "zwischenzeitlich verändert. "
                            "Bitte lade die Seite neu."
                        )

                        return self.form_invalid(form)


                # Aktuelle Zuordnung zunächst beibehalten
                target_id = current_variable.vallab_id


                # 4. Gewünschte Containeraktion durchführen

                if action in ("create", "duplicate"):

                    container = create_vallab(
                        name=name,
                        values=values,
                    )

                    target_id = container.pk


                elif action == "edit":

                    container = update_vallab(
                        container_id=current_variable.vallab_id,
                        name=name,
                        values=values,
                        expected_updated_at=source_updated_at,
                    )

                    target_id = container.pk


                elif action == "unlink":

                    target_id = None


                elif action == "select":

                    container = (
                        ValLab.objects
                        .select_for_update()
                        .filter(pk=selected_id)
                        .first()
                    )

                    if container is None:

                        form.add_error(
                            "vallab_target_id",
                            "Der ausgewählte Werte-Container "
                            "existiert nicht mehr."
                        )

                        return self.form_invalid(form)

                    target_id = container.pk


                # 5. Container zuordnen und Variable speichern
                form.instance.vallab_id = target_id

                response = super().form_valid(form)


        except ValLabError as exc:

            self.add_container_errors(form, exc)

            return self.form_invalid(form)


        messages.success(
            self.request,
            "Variable gespeichert."
        )

        return response


    @staticmethod
    def add_container_errors(form, exc):
        """
        Überträgt Fehler der gemeinsamen Containerlogik
        in die entsprechenden Felder des Variablenformulars.
        """

        field_mapping = {
            "vallabname": "vallab_name",
            "values": "vallab_values",
            "__all__": "vallab_action",
        }

        for field, errors in exc.error_dict.items():

            form_field = field_mapping.get(
                field,
                "vallab_action"
            )

            for error in errors:

                form.add_error(
                    form_field,
                    error
                )
    

    def get_success_url(self):
        back = self.request.GET.get("back") or self.request.POST.get("back_url") or ""
        if back and url_has_allowed_host_and_scheme(back, allowed_hosts={self.request.get_host()}):
            return back
        return self.object.get_absolute_url()
    

# View zum Löschen einer Variable
@method_decorator(require_POST, name="dispatch")
class VariableDeleteView(EditorRequiredMixin, View):
    def post(self, request, pk, *args, **kwargs):
        v = get_object_or_404(Variable, pk=pk)

        # prüfe in triadischem Modell, ob die Variable in einer locked Wave verwendet wird
        locked_via_triad = QuestionVariableWave.objects.filter(
            variable=v,
            wave__is_locked=True,
        ).exists()

        # prüfe in M2M, ob die Variable in einer locked Wave verknüpft ist
        locked_via_m2m = v.waves.filter(is_locked=True).exists()

        # Verhinderung der Löschung, wenn in einer locked Wave verwendet (doppelt sicher über beide Relationen)
        if locked_via_triad or locked_via_m2m:
            messages.error(
                request,
                "Diese Variable kann nicht gelöscht werden, weil sie mit mindestens einer abgeschlossenen Befragung verknüpft ist."
            )
            return redirect(v.get_absolute_url())

        # Rücksprungziel
        # an welchen Fragen hängt die Variable?
        qids = list(
            QuestionVariableWave.objects
            .filter(variable=v)
            .values_list("question_id", flat=True)
            .distinct()
        )

        # wenn nur eine Frage, dann dahin zurück, sonst zur Übrsicht
        redirect_url = None
        if len(qids) == 1:
            redirect_url = reverse("questions:question_detail", kwargs={"pk": qids[0]})
        else:
            redirect_url = reverse("waves:survey_list")

        varname = v.varname 

        v.delete()

        messages.success(request, f"Variable '{varname}' wurde gelöscht.")
        return redirect(redirect_url)



# AJAX-Endpoint für Variablen-Vorschläge
# Liefert schnelle Vorschläge für den Variablen-Connector
class VariableSuggestView(View):

    def get(self, request, *args, **kwargs):
        q = (request.GET.get("q") or "").strip().lower()

        if len(q) < 2:
            return JsonResponse([], safe=False)

        qs = (
            Variable.objects
            .filter(is_technical=False) # technische Variablen für den var-connector ausschließen
            .filter(
                Q(varname__istartswith=q) |
                Q(varname__icontains=q)   # optional (Performance noch testen)
            )
            .order_by("varname")
            .only("id", "varname", "varlab")[:30]
        )

        results = []
        for v in qs:
            label = v.varname
            if v.varlab:
                lab = v.varlab.strip()
                if len(lab) > 80:
                    lab = lab[:77] + "…"
                label = f"{v.varname} — {lab}"

            results.append({
                "value": v.id,
                "text": label,
            })

        return JsonResponse(results, safe=False)
    
    
# AJAX-Endpoint: Prüft, ob ein Variablenname bereits existiert (case-insensitive)
@method_decorator(require_GET, name="dispatch")
class VariableVarnameCheckView(View):

    def get(self, request, *args, **kwargs):
        q_raw = (request.GET.get("q") or "").strip()
        q = q_raw.lower()

        if len(q) < 2:
            return JsonResponse({
                "query": q_raw,
                "normalized": q,
                "is_valid_length": False,
                "exists_exact": False,
                "suggestions": [],
            })

        exists_exact = Variable.objects.filter(varname__iexact=q).exists()

        suggestions_qs = (
            Variable.objects
            .filter(varname__istartswith=q)
            .order_by("varname")
            .values_list("varname", flat=True)[:12]
        )

        return JsonResponse({
            "query": q_raw,
            "normalized": q,
            "is_valid_length": True,
            "exists_exact": exists_exact,
            "suggestions": list(suggestions_qs),
        })


# AJAX: Quickcreate für neue Variable (nur varname, ohne Verknüpfung mit Befragungen / Questions)
# Minimalvariante für den Question-Variable-Connector
@method_decorator(require_POST, name="dispatch")
class VariableQuickCreateView(View):

    def post(self, request, *args, **kwargs):
        varname = (request.POST.get("varname") or "").strip()

        if len(varname) <2:
            return JsonResponse({"ok": False, "error": "Der Variablenname muss mindestens 2 Zeichen haben."}, status=400)
        
        if Variable.objects.filter(varname__iexact=varname).exists():
            return JsonResponse({"ok": False, "error": "Dieser Variablenname ist bereits vergeben."}, status=409)

        v = Variable.objects.create(
            varname=varname,
            is_technical=False,
        )

        return JsonResponse({
            "ok": True,
            "id": v.id,
            "varname": v.varname,
            "text": v.varname,
        })
    


# AJAX: Quickcreate für neue Variable + Verknüpfung mit einer Question + Waves
# Variante für den Start aus der Question-Detail-View
@method_decorator(require_POST, name="dispatch")
class VariableQuickCreateForQuestionView(EditorRequiredMixin, View):

    def post(self, request, *args, **kwargs):
        varname = (request.POST.get("varname") or "").strip()
        mode = (request.POST.get("mode") or "later").strip()
        question_id = request.POST.get("question_id")
        wave_ids_raw = request.POST.getlist("wave_ids")

        if len(varname) < 2:
            return JsonResponse({"ok": False, "error": "Der Variablenname muss mindestens 2 Zeichen haben."}, status=400)

        if Variable.objects.filter(varname__iexact=varname).exists():
            return JsonResponse({"ok": False, "error": "Dieser Variablenname ist bereits vergeben."}, status=409)

        if not question_id:
            return JsonResponse({"ok": False, "error": "question_id fehlt."}, status=400)

        question = get_object_or_404(Question, pk=question_id)

        if not wave_ids_raw:
            return JsonResponse({"ok": False, "error": "Bitte wähle mindestens eine Befragungsgruppe aus."}, status=400)

        try:
            wave_ids = [int(x) for x in wave_ids_raw]
        except ValueError:
            return JsonResponse({"ok": False, "error": "Ungültige Gruppen-Auswahl."}, status=400)

        # nur Waves der Frage, die NICHT locked sind
        allowed_waves_qs = question.waves.filter(is_locked=False)
        allowed_ids = set(allowed_waves_qs.values_list("id", flat=True))

        if not set(wave_ids).issubset(allowed_ids):
            return JsonResponse(
                {"ok": False, "error": "Mindestens eine ausgewählte Befragungsgruppe ist nicht zulässig (ggf. locked)."},
                status=400
            )

        with transaction.atomic():
            v = Variable.objects.create(varname=varname, is_technical=False)

            # Triadisches Modell Question-Variable-Wave
            QuestionVariableWave.objects.bulk_create(
                [QuestionVariableWave(question=question, variable=v, wave_id=w) for w in wave_ids],
                ignore_conflicts=True,
            )

            # M2M Variable-Waves
            WavesThrough = Variable._meta.get_field("waves").remote_field.through
            WavesThrough.objects.bulk_create(
                [WavesThrough(variable_id=v.id, wave_id=w) for w in wave_ids],
                ignore_conflicts=True,
            )

        # Redirect-URL je nach Modus ("complete"--> editform mit back-Parameter vs. "later"--> Question-Detail), 
        if mode == "complete":
            back = reverse("questions:question_detail", kwargs={"pk": question.id})
            redirect_url = f"{reverse('variables:variable_edit', kwargs={'pk': v.id})}?back={back}"
        else:
            redirect_url = reverse("questions:question_detail", kwargs={"pk": question.id})

        return JsonResponse({
            "ok": True,
            "variable": {"id": v.id, "varname": v.varname},
            "redirect_url": redirect_url,
        })


# ---- LABELCONTAINERÜBERSICHT ------------------------


class ValLabListView(LoginRequiredMixin, View):

    def get(self, request, *args, **kwargs):

        return render(
            request,
            "variables/vallab_list.html",
        )




# AJAX-Endpoint für die Suche nach Wertelabelcontainern
@method_decorator(require_GET, name="dispatch")
class ValLabSearchView(LoginRequiredMixin, View):

    results_per_page = 20

    def get(self, request, *args, **kwargs):

        q = (request.GET.get("q") or "").strip()
        lock_filter = request.GET.get("locked", "")
        usage_filter = request.GET.get("usage", "")

        # Container, die in abgeschlossenen
        # Befragungen verwendet werden
        locked_variables = (
            Variable.objects
            .filter(vallab_id=OuterRef("pk"))
            .filter(
                Q(waves__is_locked=True)
                | Q(
                    question_variable_wave_links__wave__is_locked=True
                )
            )
        )

        containers = ValLab.objects.all()

        # Suche nach Containernamen
        if q:
            containers = containers.filter(
                vallabname__icontains=q
            )

        # Zusatzinformationen direkt in der Datenbank ermitteln
        containers = (
            containers
            .values("id", "vallabname")
            .annotate(
                value_count=Func(
                    F("values"),
                    function="jsonb_array_length",
                    output_field=IntegerField(),
                ),
                usage_count=Count(
                    "variables",
                    distinct=True,
                ),
                locked=Exists(locked_variables),
            )
            .order_by("vallabname", "id")
        )

        # Filter nach Sperrstatus
        if lock_filter == "locked":
            containers = containers.filter(locked=True)

        elif lock_filter == "unlocked":
            containers = containers.filter(locked=False)


        # Filter nach Verwendung
        if usage_filter == "used":
            containers = containers.filter(usage_count__gt=0)

        elif usage_filter == "unused":
            containers = containers.filter(usage_count=0)


        paginator = Paginator(
            containers,
            self.results_per_page,
        )

        page_obj = paginator.get_page(
            request.GET.get("page", 1)
        )

        return JsonResponse({
            "query": q,
            "count": paginator.count,
            "page": page_obj.number,
            "num_pages": paginator.num_pages,
            "has_next": page_obj.has_next(),
            "has_previous": page_obj.has_previous(),
            "results": list(page_obj.object_list),
        })

# AJAX-Endpoint für die Detailinformationen
# eines Wertelabelcontainers
@method_decorator(require_GET, name="dispatch")
class ValLabDetailView(LoginRequiredMixin, View):

    value_preview_limit = 20
    variable_preview_limit = 20

    def get(self, request, pk, *args, **kwargs):

        container = get_object_or_404(
            ValLab,
            pk=pk,
        )

        values = container.values_sorted

        usage_queryset = (
            container.variables
            .order_by("varname", "id")
        )

        usage_count = usage_queryset.count()

        # Vollständige Wertelabel nur bei expliziter Anforderung
        full_values = (
            request.GET.get("full") == "1"
        )

        if full_values:
            returned_values = values
        else:
            returned_values = values[
                :self.value_preview_limit
            ]

        # Vollständige Verwendungsliste nur bei
        # expliziter Anforderung zurückgeben
        full_usage = (
            request.GET.get("full_usage") == "1"
        )

        used_by_queryset = usage_queryset.values(
            "id",
            "varname",
            "varlab",
        )

        if not full_usage:
            used_by_queryset = used_by_queryset[
                :self.variable_preview_limit
            ]

        used_by = list(used_by_queryset)

        return JsonResponse({
            "id": container.pk,
            "vallabname": container.vallabname,
            "locked": container.is_locked,
            "value_count": len(values),
            "usage_count": usage_count,
            "updated_at": container.updated_at.isoformat(),

            "values": returned_values,
            "values_truncated": (
                len(returned_values) < len(values)
            ),

            "used_by": used_by,
            "usage_truncated": (
                len(used_by) < usage_count
            ),
        })



# AJAX-Endpoint zum eigenständigen Erstellen
# und Bearbeiten von Wertelabelcontainern
@method_decorator(require_POST, name="dispatch")
class ValLabSaveView(EditorRequiredMixin, View):

    def post(self, request, pk=None, *args, **kwargs):

        form = ValLabForm(request.POST)

        if not form.is_valid():

            return JsonResponse({
                "ok": False,
                "errors": {
                    field: list(errors)
                    for field, errors in form.errors.items()
                },
            }, status=400)


        name = form.cleaned_data["vallabname"]
        values = form.cleaned_data["values"]

        expected_updated_at = form.cleaned_data.get(
            "updated_at"
        )


        # Bei einer Bearbeitung muss der ursprüngliche
        # Bearbeitungsstand bekannt sein
        if pk is not None and not expected_updated_at:

            return JsonResponse({
                "ok": False,
                "errors": {
                    "updated_at": [
                        "Der ursprüngliche Bearbeitungsstand "
                        "fehlt. Bitte lade den Container erneut."
                    ],
                },
            }, status=400)


        try:

            # Neuen Container erstellen
            if pk is None:

                container = create_vallab(
                    name=name,
                    values=values,
                )


            # Bestehenden Container bearbeiten
            else:

                container = update_vallab(
                    container_id=pk,
                    name=name,
                    values=values,
                    expected_updated_at=expected_updated_at,
                )


        except ValLabError as exc:

            return JsonResponse({
                "ok": False,
                "errors": exc.message_dict,
            }, status=400)


        return JsonResponse({
            "ok": True,
            "id": container.pk,
            "vallabname": container.vallabname,
            "updated_at": container.updated_at.isoformat(),
            "message": "Werte-Container gespeichert.",
        }, status=201 if pk is None else 200)


# AJAX-Endpoint zum Löschen eines Wertelabelcontainers
@method_decorator(require_POST, name="dispatch")
class ValLabDeleteView(EditorRequiredMixin, View):

    def post(self, request, pk, *args, **kwargs):

        form = ValLabDeleteForm(request.POST)

        if not form.is_valid():

            return JsonResponse({
                "ok": False,
                "errors": {
                    field: list(errors)
                    for field, errors in form.errors.items()
                },
            }, status=400)


        try:

            delete_vallab(
                container_id=pk,
                expected_updated_at=(
                    form.cleaned_data["updated_at"]
                ),
                expected_usage_count=(
                    form.cleaned_data["usage_count"]
                ),
            )


        except ValLabError as exc:

            return JsonResponse({
                "ok": False,
                "errors": exc.message_dict,
            }, status=400)


        return JsonResponse({
            "ok": True,
            "message": "Werte-Container gelöscht.",
        })