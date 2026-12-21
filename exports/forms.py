from django import forms

from bookmarks.models import BookmarkList
from waves.models import Survey, Wave


# ---------------------------------------------------------
# Verfügbare Exporttypen
# ---------------------------------------------------------

SURVEY_EXPORT_TYPES = [
    ("questions_compact", "Kompakte Fragenübersicht"),
    ("questions_detail", "Detaillierte Fragenübersicht"),
    ("variables", "Variablenübersicht"),
]

BOOKMARK_EXPORT_TYPES = [
    ("all", "Gesamte Merkliste"),
    ("pages", "Nur Seiten"),
    ("questions", "Nur Fragen"),
    ("variables", "Nur Variablen"),
]


# ---------------------------------------------------------
# Hilfsklassen für die Auswahl der Befragtengruppe
# ---------------------------------------------------------

class WaveSelect(forms.Select):

    def create_option(self, name, value, label, selected,
                      index, subindex=None, attrs=None):

        option = super().create_option(
            name, value, label, selected,
            index, subindex, attrs,
        )

        instance = getattr(value, "instance", None)

        if instance is not None:
            option["attrs"]["data-survey"] = instance.survey_id

        return option


class WaveChoiceField(forms.ModelChoiceField):

    def label_from_instance(self, obj):
        return f"{obj.cycle} – {obj.instrument}"


# ---------------------------------------------------------
# Export von Befragungen
# ---------------------------------------------------------

class SurveyExportForm(forms.Form):

    survey = forms.ModelChoiceField(
        label="Befragung",
        queryset=Survey.objects.all(),
        empty_label="Befragung auswählen",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    wave = WaveChoiceField(
        label="Befragtengruppe",
        queryset=Wave.objects.filter(
            survey__isnull=False
        ).order_by("cycle", "instrument", "id"),
        empty_label="Alle Befragtengruppen",
        required=False,
        widget=WaveSelect(attrs={"class": "form-select"}),
    )

    export_type = forms.ChoiceField(
        label="Exporttyp",
        choices=SURVEY_EXPORT_TYPES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def clean(self):
        cleaned_data = super().clean()

        survey = cleaned_data.get("survey")
        wave = cleaned_data.get("wave")
        export_type = cleaned_data.get("export_type")

        if survey and wave and wave.survey_id != survey.pk:
            self.add_error(
                "wave",
                "Die Befragtengruppe gehört nicht zur ausgewählten Befragung.",
            )

        if export_type == "questions_detail" and not wave:
            self.add_error(
                "wave",
                "Bitte wähle für den detaillierten Fragenexport "
                "eine Befragtengruppe aus.",
            )

        return cleaned_data


# ---------------------------------------------------------
# Export von persönlichen Merklisten
# ---------------------------------------------------------

class BookmarkExportForm(forms.Form):

    bookmark = forms.ModelChoiceField(
        label="Merkliste",
        queryset=BookmarkList.objects.none(),
        empty_label="Merkliste auswählen",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    export_type = forms.ChoiceField(
        label="Exporttyp",
        choices=BOOKMARK_EXPORT_TYPES,
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["bookmark"].queryset = (
            BookmarkList.objects.filter(user=user)
        )