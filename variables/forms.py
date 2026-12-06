# variables/forms.py

from django import forms
from .models import Variable, validate_vallab_values

# Form for creating and updating Variable instances
class VariableForm(forms.ModelForm):

    VALLAB_ACTION_CHOICES = [
        ("keep", "Unverändert lassen"),
        ("create", "Neu erstellen"),
        ("edit", "Bearbeiten"),
        ("duplicate", "Duplizieren"),
        ("unlink", "Zuordnung lösen"),
        ("select", "Container auswählen"),
    ]

    vallab_action = forms.ChoiceField(
        choices=VALLAB_ACTION_CHOICES,
        required=False,
        initial="keep",
        widget=forms.HiddenInput(),
    )

    vallab_name = forms.CharField(
        max_length=255,
        required=False,
        widget=forms.HiddenInput(),
    )

    vallab_values = forms.JSONField(
        required=False,
        widget=forms.HiddenInput(),
    )

    vallab_source_id = forms.IntegerField(
        required=False,
        widget=forms.HiddenInput(),
    )

    vallab_source_updated_at = forms.CharField(
        required=False,
        widget=forms.HiddenInput(),
    )

    vallab_target_id = forms.IntegerField(
        required=False,
        min_value=1,
        widget=forms.HiddenInput(),
    )

    class Meta:
        model = Variable
        fields = [
            "varname", "varlab", "comment",
            "ver", "reason_ver",
            "gen", "reason_gen",
            "plausi", "reason_plausi",
            "flag", "reason_flag",
        ]
        widgets = {
            "varname": forms.TextInput(attrs={"class": "form-control", "autocomplete": "off"}),
            "varlab": forms.TextInput(attrs={"class": "form-control"}),
            "comment": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "ver": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "gen": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "plausi": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "flag": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "reason_ver": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "reason_gen": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "reason_plausi": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "reason_flag": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }

    def clean_varname(self):
        varname = (self.cleaned_data.get("varname") or "").strip()
        if len(varname) < 2:
            raise forms.ValidationError("Der Variablenname muss mindestens 2 Zeichen haben.")

        qs = Variable.objects.filter(varname__iexact=varname)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)

        if qs.exists():
            raise forms.ValidationError("Dieser Variablenname ist bereits vergeben.")

        return varname


    def clean(self):
        cleaned = super().clean()

        action = cleaned.get("vallab_action") or "keep"
        name = cleaned.get("vallab_name")
        values = cleaned.get("vallab_values")

        cleaned["vallab_action"] = action

        # Keine Bearbeitung des Containers erforderlich
        if action in ("keep", "unlink"):
            return cleaned

        # Bestehenden Container auswählen
        if action == "select":

            if not cleaned.get("vallab_target_id"):
                self.add_error(
                    "vallab_target_id",
                    "Bitte wähle einen Werte-Container aus."
                )

            return cleaned

        # Bearbeiten und Duplizieren setzen einen
        # bestehenden Container voraus
        if action in ("edit", "duplicate"):
            if not self.instance.vallab_id:
                self.add_error(
                    "vallab_action",
                    "Es ist kein Werte-Container zugeordnet."
                )
                return cleaned

        # Gesperrte Container dürfen nicht verändert werden
        if action == "edit":
            if self.instance.vallab.is_locked:
                self.add_error(
                    "vallab_action",
                    "Dieser Werte-Container ist gesperrt."
                )
                return cleaned

        # Name des Containers prüfen
        if not name:
            self.add_error(
                "vallab_name",
                "Bitte gib einen Containernamen ein."
            )

        # Wertelabel prüfen
        if not isinstance(values, list):
            self.add_error(
                "vallab_values",
                "Es wurde keine gültige Wertelabelliste übergeben."
            )
        else:
            try:
                validate_vallab_values(values)
            except forms.ValidationError as exc:
                self.add_error("vallab_values", exc)

        return cleaned



# Formular für die Bearbeitung
# von Wertelabelcontainern
class ValLabForm(forms.Form):

    vallabname = forms.CharField(
        max_length=255,
        error_messages={
            "required":
                "Bitte gib einen Containernamen ein.",

            "max_length":
                "Der Containername darf maximal "
                "255 Zeichen enthalten.",
        },
    )

    values = forms.JSONField(
        required=False,
        error_messages={
            "invalid":
                "Es wurde keine gültige "
                "Wertelabelliste übergeben.",
        },
    )

    updated_at = forms.CharField(
        required=False,
        max_length=100,
    )


# Formular für die Löschung eines Wertelabelcontainers
class ValLabDeleteForm(forms.Form):

    updated_at = forms.CharField(
        max_length=100,
    )

    usage_count = forms.IntegerField(
        min_value=0,
    )