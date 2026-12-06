from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from .models import ValLab, Variable


class ValLabError(ValidationError):
    """
    Erwarteter Validierungs- oder Bearbeitungskonflikt
    bei einem Wertelabelcontainer.
    """
    pass


# ========================================
# 1. Container validieren und speichern
# ========================================

def _save_container(container):

    # Grundlegende Prüfung der übergebenen Daten
    if not isinstance(container.values, list):

        raise ValLabError({
            "values":
                "Es wurde keine gültige Wertelabelliste übergeben."
        })

    if not container.vallabname or not container.vallabname.strip():

        raise ValLabError({
            "vallabname":
                "Bitte gib einen Containernamen ein."
        })


    # Vollständige Modellvalidierung
    try:

        container.full_clean()

    except ValidationError as exc:

        errors = {}

        for field, field_errors in exc.error_dict.items():

            errors[field] = []

            for error in field_errors:

                if (
                    field == "vallabname"
                    and error.code == "unique"
                ):

                    errors[field].append(
                        "Dieser Containername ist bereits vergeben."
                    )

                else:

                    errors[field].append(error)

        raise ValLabError(errors) from exc


    # Container speichern
    original_pk = container.pk

    try:

        with transaction.atomic():

            container.save()

    except IntegrityError as exc:

        # Namenskonflikt durch parallele Speicherung
        conflicts = ValLab.objects.filter(
            vallabname=container.vallabname
        )

        if original_pk is not None:

            conflicts = conflicts.exclude(
                pk=original_pk
            )

        if conflicts.exists():

            raise ValLabError({
                "vallabname":
                    "Dieser Containername ist bereits vergeben."
            }) from exc

        # Andere Datenbankfehler nicht verschleiern
        raise

    return container


# ========================================
# 2. Neuen Container erstellen
# ========================================

def create_vallab(*, name, values):

    container = ValLab(
        vallabname=name,
        values=values,
    )

    return _save_container(container)


# ========================================
# 3. Bestehenden Container bearbeiten
# ========================================

@transaction.atomic
def update_vallab(
    *,
    container_id,
    name,
    values,
    expected_updated_at,
):

    # Aktuellen Stand des Containers abrufen
    container = (
        ValLab.objects
        .select_for_update()
        .filter(pk=container_id)
        .first()
    )

    if container is None:

        raise ValLabError({
            "__all__":
                "Dieser Werte-Container existiert nicht mehr."
        })


    # Sperrstatus erneut prüfen
    if container.is_locked:

        raise ValLabError({
            "__all__":
                "Dieser Werte-Container ist gesperrt "
                "und kann nicht verändert werden."
        })


    # Zwischenzeitliche Bearbeitung prüfen
    if (
        container.updated_at.isoformat()
        != expected_updated_at
    ):

        raise ValLabError({
            "__all__":
                "Dieser Werte-Container wurde "
                "zwischenzeitlich verändert. "
                "Bitte lade die Seite neu."
        })


    # Änderungen übernehmen
    container.vallabname = name
    container.values = values

    return _save_container(container)


# ========================================
# 4. Bestehenden Container löschen
# ========================================

@transaction.atomic
def delete_vallab(
    *,
    container_id,
    expected_updated_at,
    expected_usage_count,
):

    # Verwendende Variablen sperren.
    # Reihenfolge wie bei der Variablenbearbeitung:
    # zunächst Variable, anschließend Container.
    variable_ids = list(
        Variable.objects
        .select_for_update()
        .filter(vallab_id=container_id)
        .order_by("pk")
        .values_list("pk", flat=True)
    )


    # Aktuellen Stand des Containers abrufen
    container = (
        ValLab.objects
        .select_for_update()
        .filter(pk=container_id)
        .first()
    )

    if container is None:

        raise ValLabError({
            "__all__":
                "Dieser Werte-Container existiert nicht mehr."
        })


    # Sperrstatus erneut prüfen
    if container.is_locked:

        raise ValLabError({
            "__all__":
                "Dieser Werte-Container ist gesperrt "
                "und kann nicht gelöscht werden."
        })


    # Zwischenzeitliche Containeränderungen prüfen
    if (
        container.updated_at.isoformat()
        != expected_updated_at
    ):

        raise ValLabError({
            "__all__":
                "Dieser Werte-Container wurde zwischenzeitlich "
                "verändert. Bitte lade ihn erneut."
        })


    # Aktuelle Variablenzuordnungen prüfen
    current_variable_ids = list(
        container.variables
        .order_by("pk")
        .values_list("pk", flat=True)
    )

    if (
        current_variable_ids != variable_ids
        or len(current_variable_ids) != expected_usage_count
    ):

        raise ValLabError({
            "__all__":
                "Die Verwendung dieses Containers hat sich "
                "zwischenzeitlich verändert. "
                "Bitte lade ihn erneut."
        })


    # Container löschen.
    # Variablen bleiben erhalten (SET_NULL).
    container.delete()