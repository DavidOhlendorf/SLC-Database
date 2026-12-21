from django.template import context
from django.views.generic import TemplateView
from django.http import HttpResponseBadRequest

from .excel import ExportError

from accounts.mixins import EditorRequiredMixin

from .forms import SurveyExportForm, BookmarkExportForm

from .question_exports import (
    export_questions_compact,
    export_questions_detail,
)

from .variable_exports import export_variables
from .bookmark_exports import export_bookmark


class ExportCenterView(EditorRequiredMixin, TemplateView):

    template_name = "exports/overview.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        if "form" in context:
            return context

        source = self.request.GET.get("source", "survey")

        if source not in ("survey", "bookmark"):
            source = "survey"

        if source == "bookmark":

            form = BookmarkExportForm(
                user=self.request.user,
                initial={
                    "bookmark": self.request.GET.get("bookmark"),
                },
            )

        else:

            form = SurveyExportForm(
                initial={
                    "survey": self.request.GET.get("survey"),
                    "wave": self.request.GET.get("wave"),
                },
            )

        context["source"] = source
        context["form"] = form

        return context



    def post(self, request, *args, **kwargs):

        source = request.POST.get("source")

        if source == "survey":
            form = SurveyExportForm(request.POST)

        elif source == "bookmark":
            form = BookmarkExportForm(
                request.POST,
                user=request.user,
            )

        else:
            return HttpResponseBadRequest(
                "Ungültige Datenquelle."
            )

        if form.is_valid():

            export_type = form.cleaned_data["export_type"]

            try:

                if (
                    source == "survey"
                    and export_type == "questions_compact"
                ):
                    return export_questions_compact(
                        survey=form.cleaned_data["survey"],
                        wave=form.cleaned_data["wave"],
                    )

                if (
                    source == "survey"
                    and export_type == "questions_detail"
                ):
                    return export_questions_detail(
                        survey=form.cleaned_data["survey"],
                        wave=form.cleaned_data["wave"],
                    )

                if (
                    source == "survey"
                    and export_type == "variables"
                ):
                    return export_variables(
                        survey=form.cleaned_data["survey"],
                        wave=form.cleaned_data["wave"],
                    )

                if source == "bookmark":
                    return export_bookmark(
                        bookmark=form.cleaned_data["bookmark"],
                        export_type=export_type,
                    )
                                
                form.add_error(
                    None,
                    "Dieser Exporttyp steht noch nicht zur Verfügung.",
                )

            except ExportError as exc:
                form.add_error(None, str(exc))

        return self.render_to_response(
            self.get_context_data(
                source=source,
                form=form,
            )
        )