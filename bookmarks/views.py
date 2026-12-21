from django.http import JsonResponse, Http404
from django.urls import reverse
from django.db import IntegrityError, transaction
from django.db.models import Count, OuterRef, Subquery
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import (
    require_POST,
    require_http_methods,
    require_safe,
)

from .forms import BookmarkListForm
from .models import BookmarkList

from pages.models import WavePage, WavePageQuestion
from questions.models import Question
from questions.formatting import strip_pv_formatting
from variables.models import Variable




# ---------------------------------------------------------
# Übersicht und Auswahl einer Merkliste
# ---------------------------------------------------------

BOOKMARK_FILTERS = {
    "all": "Alle",
    "pages": "Seiten",
    "questions": "Fragen",
    "variables": "Variablen",
}


def _get_bookmark_filter(value):
    return value if value in BOOKMARK_FILTERS else "all"


def _get_bookmark_items(bookmark_list, selected_type):
    """
    Bereitet die gespeicherten Elemente für eine einheitliche
    Darstellung auf der Merklistenübersicht vor.
    """

    items = []

    # -----------------------------------------------------
    # Seiten
    # -----------------------------------------------------

    if selected_type in {"all", "pages"}:

        pages = (
            bookmark_list.pages
            .annotate(
                preview_questiontext=Subquery(
                    WavePageQuestion.objects
                    .filter(wave_page_id=OuterRef("pk"))
                    .order_by("sort_order", "pk")
                    .values("question__questiontext")[:1]
                )
            )
            .only(
                "id",
                "pagename",
                "page_heading",
                "introduction",
                "questionnaire_part",
            )
            .order_by("pagename", "pk")
        )

        for page in pages:

            preview = (
                page.page_heading
                or page.introduction
                or page.preview_questiontext
                or ""
            )

            items.append({
                "kind": "page",
                "id": page.pk,
                "label": "Seite",
                "tone": "tone-survey",
                "title": page.pagename,
                "subtitle": strip_pv_formatting(preview),
                "meta": page.get_questionnaire_part_display(),
                "detail_url": reverse(
                    "pages:page-detail",
                    args=[page.pk],
                ),
            })

    # -----------------------------------------------------
    # Fragen
    # -----------------------------------------------------

    if selected_type in {"all", "questions"}:

        questions = (
            bookmark_list.questions
            .only(
                "id",
                "questiontext",
                "question_type",
                "question_type_other",
                "version_group_id",
                "version_number",
            )
            .order_by("questiontext", "pk")
        )

        for question in questions:

            question_type = (
                question.get_question_type_display()
            )

            if (
                question.question_type == "other"
                and question.question_type_other
            ):
                question_type = question.question_type_other

            meta_parts = []

            if question_type:
                meta_parts.append(question_type)

            if question.version_group_id:
                meta_parts.append(
                    f"Version {question.version_number}"
                )

            meta_parts.append(f"ID {question.pk}")

            items.append({
                "kind": "question",
                "id": question.pk,
                "label": "Frage",
                "tone": "tone-question",
                "title": (
                    strip_pv_formatting(question.questiontext)
                    or "Frage ohne Fragetext"
                ),
                "subtitle": "",
                "meta": " · ".join(meta_parts),
                "detail_url": reverse(
                    "questions:question_detail",
                    args=[question.pk],
                ),
            })

    # -----------------------------------------------------
    # Variablen
    # -----------------------------------------------------

    if selected_type in {"all", "variables"}:

        variables = (
            bookmark_list.variables
            .only("id", "varname", "varlab")
            .order_by("varname", "pk")
        )

        for variable in variables:

            items.append({
                "kind": "variable",
                "id": variable.pk,
                "label": "Variable",
                "tone": "tone-variable",
                "title": variable.varname,
                "subtitle": variable.varlab or "",
                "meta": "",
                "detail_url": reverse(
                    "variables:variable_detail",
                    args=[variable.pk],
                ),
            })

    return items


@login_required
@require_safe
def bookmark_overview(request, pk=None):

    queryset = BookmarkList.objects.filter(
        user=request.user
    )

    bookmark_lists = list(queryset)

    # Ausgewählte Liste bestimmen
    if pk is not None:

        selected_list = next(
            (
                item for item in bookmark_lists
                if item.pk == pk
            ),
            None,
        )

        if selected_list is None:
            raise Http404

    else:

        selected_list = (
            bookmark_lists[0] if bookmark_lists else None
        )

    # Aktiven Elementtyp bestimmen
    selected_type = _get_bookmark_filter(
        request.GET.get("type", "all")
    )

    # -----------------------------------------------------
    # Anzahl der Elemente je Liste und Objekttyp
    # -----------------------------------------------------

    counts_by_list = {
        item.pk: {
            "pages": 0,
            "questions": 0,
            "variables": 0,
        }
        for item in bookmark_lists
    }

    if bookmark_lists:

        for relation in [
            "pages",
            "questions",
            "variables",
        ]:

            counts = (
                queryset
                .values_list("pk")
                .annotate(total=Count(relation))
                .order_by()
            )

            for list_id, total in counts:
                counts_by_list[list_id][relation] = total

    for item in bookmark_lists:

        item.item_count = sum(
            counts_by_list[item.pk].values()
        )

    # -----------------------------------------------------
    # Inhalte der ausgewählten Liste
    # -----------------------------------------------------

    bookmark_items = []
    bookmark_filters = []

    if selected_list:

        bookmark_items = _get_bookmark_items(
            selected_list,
            selected_type,
        )

        selected_counts = {
            **counts_by_list[selected_list.pk],
            "all": selected_list.item_count,
        }

        bookmark_filters = [
            (key, label, selected_counts[key])
            for key, label in BOOKMARK_FILTERS.items()
        ]

    return render(
        request,
        "bookmarks/overview.html",
        {
            "bookmark_lists": bookmark_lists,
            "selected_list": selected_list,
            "selected_type": selected_type,
            "bookmark_items": bookmark_items,
            "bookmark_filters": bookmark_filters,
        },
    )


# ---------------------------------------------------------
# Neue Merkliste erstellen
# ---------------------------------------------------------

@login_required
@require_http_methods(["GET", "POST"])
def bookmark_create(request):

    form = BookmarkListForm(
        request.POST if request.method == "POST" else None,
        user=request.user,
    )

    if request.method == "POST" and form.is_valid():
        bookmark_list = form.save(commit=False)
        bookmark_list.user = request.user
        bookmark_list.save()

        messages.success(
            request,
            "Merkliste erfolgreich erstellt.",
        )

        return redirect(
            "bookmarks:detail",
            pk=bookmark_list.pk,
        )

    return render(
        request,
        "bookmarks/form.html",
        {
            "form": form,
            "bookmark_list": None,
        },
    )



# ---------------------------------------------------------
# Merkliste bearbeiten
# ---------------------------------------------------------

@login_required
@require_http_methods(["GET", "POST"])
def bookmark_edit(request, pk):

    bookmark_list = get_object_or_404(
        BookmarkList,
        pk=pk,
        user=request.user,
    )

    form = BookmarkListForm(
        request.POST if request.method == "POST" else None,
        instance=bookmark_list,
        user=request.user,
    )

    if request.method == "POST" and form.is_valid():
        form.save()

        messages.success(
            request,
            "Merkliste erfolgreich gespeichert.",
        )

        return redirect(
            "bookmarks:detail",
            pk=bookmark_list.pk,
        )

    return render(
        request,
        "bookmarks/form.html",
        {
            "form": form,
            "bookmark_list": bookmark_list,
        },
    )



# ---------------------------------------------------------
# Merkliste löschen
# ---------------------------------------------------------

@login_required
@require_POST
def bookmark_delete(request, pk):

    bookmark_list = get_object_or_404(
        BookmarkList,
        pk=pk,
        user=request.user,
    )

    bookmark_list.delete()

    messages.success(
        request,
        "Merkliste erfolgreich gelöscht.",
    )

    return redirect("bookmarks:overview")



# ---------------------------------------------------------
# Zuordnung von Elementen zu Merklisten
# ---------------------------------------------------------

BOOKMARK_TARGETS = {
    "page": (WavePage, "pages"),
    "question": (Question, "questions"),
    "variable": (Variable, "variables"),
}


def _bookmark_state(user, target, relation):

    bookmark_lists = BookmarkList.objects.filter(user=user)

    selected_ids = set(
        bookmark_lists.filter(
            **{relation: target}
        ).values_list("pk", flat=True)
    )

    return {
        "saved": bool(selected_ids),
        "lists": [
            {
                "id": item.pk,
                "name": item.name,
                "selected": item.pk in selected_ids,
            }
            for item in bookmark_lists
        ],
    }


@login_required
@never_cache
@require_http_methods(["GET", "POST"])
def bookmark_membership(request, kind, object_id):

    if kind not in BOOKMARK_TARGETS:
        raise Http404

    model, relation = BOOKMARK_TARGETS[kind]

    target = get_object_or_404(
        model,
        pk=object_id,
    )

    # Aktuelle Zuordnungen abrufen
    if request.method == "GET":
        return JsonResponse(
            _bookmark_state(request.user, target, relation)
        )

    action = request.POST.get("action")

    # Neue Liste mit dem ausgewählten Element erstellen
    if action == "create":

        form = BookmarkListForm(
            request.POST,
            user=request.user,
        )

        if not form.is_valid():
            return JsonResponse(
                {
                    "error": (
                        form.errors.get("name", [
                            "Die Merkliste konnte nicht erstellt werden."
                        ])[0]
                    ),
                },
                status=400,
            )

        try:
            with transaction.atomic():

                bookmark_list = form.save(commit=False)
                bookmark_list.user = request.user
                bookmark_list.save()

                getattr(bookmark_list, relation).add(target)

        except IntegrityError:
            if BookmarkList.objects.filter(
                user=request.user,
                name=form.cleaned_data["name"],
            ).exists():
                return JsonResponse(
                    {
                        "error": (
                            "Du hast bereits eine Merkliste "
                            "mit diesem Namen."
                        )
                    },
                    status=400,
                )

            raise

    # Element hinzufügen oder entfernen
    elif action in {"add", "remove"}:

        try:
            list_id = int(request.POST.get("list_id", ""))
        except (ValueError, TypeError):
            return JsonResponse(
                {"error": "Ungültige Merkliste."},
                status=400,
            )

        if not 0 < list_id <= 2**63 - 1:
            return JsonResponse(
                {"error": "Ungültige Merkliste."},
                status=400,
            )

        bookmark_list = get_object_or_404(
            BookmarkList,
            pk=list_id,
            user=request.user,
        )

        manager = getattr(bookmark_list, relation)

        if action == "add":
            manager.add(target)
        else:
            manager.remove(target)

    else:
        return JsonResponse(
            {"error": "Ungültige Aktion."},
            status=400,
        )

    return JsonResponse(
        _bookmark_state(request.user, target, relation)
    )


@login_required
@require_POST
def bookmark_remove_item(request, pk, kind, object_id):

    bookmark_list = get_object_or_404(
        BookmarkList,
        pk=pk,
        user=request.user,
    )

    if kind not in BOOKMARK_TARGETS:
        raise Http404

    model, relation = BOOKMARK_TARGETS[kind]

    target = get_object_or_404(
        model,
        pk=object_id,
    )

    getattr(bookmark_list, relation).remove(target)

    messages.success(
        request,
        "Element aus der Merkliste entfernt.",
    )

    selected_type = _get_bookmark_filter(
        request.POST.get("type", "all")
    )

    url = reverse(
        "bookmarks:detail",
        args=[bookmark_list.pk],
    )

    return redirect(
        f"{url}?type={selected_type}"
    )