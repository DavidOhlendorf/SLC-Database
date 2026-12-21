from django import forms

from .models import BookmarkList


class BookmarkListForm(forms.ModelForm):

    class Meta:
        model = BookmarkList
        fields = ["name", "description"]

        widgets = {
            "name": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Name der Merkliste",
                    "autofocus": True,
                }
            ),
            "description": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 3,
                    "placeholder": "Optionale Beschreibung",
                }
            ),
        }

        labels = {
            "name": "Name",
            "description": "Beschreibung (optional)",
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def clean_name(self):
        name = self.cleaned_data["name"].strip()

        existing = BookmarkList.objects.filter(
            user=self.user,
            name=name,
        )

        if self.instance.pk:
            existing = existing.exclude(pk=self.instance.pk)

        if existing.exists():
            raise forms.ValidationError(
                "Du hast bereits eine Merkliste mit diesem Namen."
            )

        return name