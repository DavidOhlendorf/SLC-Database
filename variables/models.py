# variables/models.py
from django.db import models
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.db.models import Q, Case, When, Value, BooleanField


# QuerySet mit Annotations zur Vollständigkeitsprüfung von Variablen
class VariableQuerySet(models.QuerySet):
    def with_completeness(self):
        missing = (
            Q(varname__isnull=True) | Q(varname="") |
            Q(varlab__isnull=True) | Q(varlab="") 

        )
        return self.annotate(
            is_incomplete=Case(
                When(missing, then=Value(True)),
                default=Value(False),
                output_field=BooleanField(),
            )
        )




def validate_vallab_values(value):
    """
    Erwartet eine Liste von Dicts mit Keys:
    value (int), order (int), text (str).
    """
    if value is None:
        return

    if not isinstance(value, list):
        raise ValidationError("values muss eine Liste sein.")

    orders = []
    values = []

    for i, item in enumerate(value, start=1):
        if not isinstance(item, dict):
            raise ValidationError(
                f"Eintrag {i} ist kein Objekt (Dict)."
            )

        missing = {"value", "order", "text"} - set(item.keys())

        if missing:
            raise ValidationError(
                f"Eintrag {i} fehlt/fehlen Schlüssel: "
                f"{', '.join(sorted(missing))}."
            )

        # Ganzzahlen prüfen (keine booleschen Werte)
        if type(item["value"]) is not int:
            raise ValidationError(
                f"Eintrag {i}: Der Wert muss eine ganze Zahl sein."
            )

        if type(item["order"]) is not int:
            raise ValidationError(
                f"Eintrag {i}: Die Reihenfolge muss eine ganze Zahl sein."
            )

        # Sicheren Ganzzahlbereich von JavaScript berücksichtigen
        max_safe_integer = 2**53 - 1

        if abs(item["value"]) > max_safe_integer:
            raise ValidationError(
                f"Eintrag {i}: Der Wert liegt außerhalb "
                "des zulässigen Ganzzahlbereichs."
            )

        if abs(item["order"]) > max_safe_integer:
            raise ValidationError(
                f"Eintrag {i}: Die Reihenfolge liegt außerhalb "
                "des zulässigen Ganzzahlbereichs."
            )

        # Labeltext prüfen
        if not isinstance(item["text"], str):
            raise ValidationError(
                f"Eintrag {i}: Das Label muss eine Zeichenkette sein."
            )

        if "\x00" in item["text"]:
            raise ValidationError(
                f"Eintrag {i}: Das Label enthält "
                "ein unzulässiges Nullzeichen."
            )

        orders.append(item["order"])
        values.append(item["value"])

    if len(orders) != len(set(orders)):
        raise ValidationError(
            "Die 'order'-Werte müssen innerhalb "
            "eines Labelsets eindeutig sein."
        )

    if len(values) != len(set(values)):
        raise ValidationError(
            "Die Werte müssen innerhalb "
            "eines Labelsets eindeutig sein."
        )


class ValLab(models.Model):
    legacy_id = models.IntegerField(null=True, blank=True, unique=True, db_index=True)
    vallabname = models.CharField(max_length=255, unique=True)
    values = models.JSONField(default=list, blank=True, validators=[validate_vallab_values],help_text="Liste von Objekten mit Schlüsseln value (int), order (int), text (str).")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("vallabname",)

    def __str__(self):
        return self.vallabname
    
    @property
    def values_sorted(self):
        return sorted(self.values, key=lambda x: x.get("order", 0)) if isinstance(self.values, list) else []

    @property
    def is_locked(self):
        """
        Ein Wertelabelcontainer ist gesperrt, sobald mindestens
        eine ihn verwendende Variable einer gesperrten
        Befragung zugeordnet ist.
        """
        if self.pk is None:
            return False

        return self.variables.filter(
            Q(waves__is_locked=True)
            | Q(question_variable_wave_links__wave__is_locked=True)
        ).exists()

    # Hilfsfunktionen
    def as_choices(self):
        """[(value, text)] in definierter 'order'—Reihenfolge."""
        items = sorted(self.values, key=lambda x: x.get("order", 0))
        return [(item["value"], item["text"]) for item in items]

    def value_map(self):
        """{value: text} für schnelle Nachschlagezwecke."""
        return {item["value"]: item["text"] for item in self.values}


class Variable(models.Model):

    objects = VariableQuerySet.as_manager()

    legacy_id = models.PositiveIntegerField(null=True, blank=True, unique=True,)
    varname = models.CharField(max_length=50, unique=True)
    varlab = models.CharField("Variablenblabel", max_length=255,blank=True, null=True,)
    vallab = models.ForeignKey(ValLab,on_delete=models.SET_NULL,null=True,blank=True,related_name="variables",)

    waves = models.ManyToManyField("waves.Wave",related_name="variables",)

    ver = models.BooleanField("versioniert", default=False)
    gen = models.BooleanField("generiert", default=False)
    plausi = models.BooleanField("plausibilisiert", default=False)
    flag = models.BooleanField("flag", default=False)
    reason_ver = models.TextField("Grund (versioniert)", blank=True, null=True)
    reason_gen = models.TextField("Grund (generiert)", blank=True, null=True)
    reason_plausi = models.TextField("Grund (plausibilisiert)", blank=True, null=True)
    reason_flag = models.TextField("Grund (flag)", blank=True, null=True)

    is_technical = models.BooleanField("technische Variable", default=False)

    comment = models.TextField(blank=True, null=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["varname"]
        verbose_name = "Variable"
        verbose_name_plural = "Variablen"

    def __str__(self):
        return f"{self.varname} ({self.varlab})"
    
    def get_absolute_url(self):
        return reverse("variables:variable_detail", args=[self.pk])
    
    

# Through-Modell für triadische Beziehung zwischen Question, Variable und Wave    
class QuestionVariableWave(models.Model):

    question = models.ForeignKey(
        "questions.Question",
        on_delete=models.CASCADE,
        related_name="question_variable_wave_links",
    )
    variable = models.ForeignKey(
        "variables.Variable",
        on_delete=models.CASCADE,
        related_name="question_variable_wave_links",
    )
    wave = models.ForeignKey(
        "waves.Wave",
        on_delete=models.CASCADE,
        related_name="question_variable_wave_links",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["question", "variable", "wave"],
                name="uq_question_variable_wave",
            )
        ]
        indexes = [
            models.Index(fields=["question", "wave"], name="idx_qvw_question_wave"),
            models.Index(fields=["variable", "wave"], name="idx_qvw_variable_wave"),
        ]

    def __str__(self):
        return f"Q{self.question_id} ↔ V{self.variable_id} @ W{self.wave_id}"
