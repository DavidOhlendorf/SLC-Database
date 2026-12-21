from django.views.generic import TemplateView

from accounts.mixins import EditorRequiredMixin

from .forms import SurveyExportForm, BookmarkExportForm


class ExportCenterView(EditorRequiredMixin, TemplateView):

    template_name = "exports/overview.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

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