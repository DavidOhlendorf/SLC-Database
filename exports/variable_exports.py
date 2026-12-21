from django.db.models import Prefetch
from django.utils.text import slugify

from openpyxl import Workbook

from variables.models import Variable
from waves.models import Wave

from .excel import ExportError, write_table, workbook_response


# ---------------------------------------------------------
# Formatierung der Wertelabel
# ---------------------------------------------------------

def format_value_labels(vallab):

    if vallab is None:
        return ""

    values = vallab.values_sorted

    if len(values) > 50:
        return (
            f"{len(values)} Wertelabel "
            "(aufgrund des Umfangs nicht dargestellt)"
        )

    return "\n".join(
        f"{entry['value']}: {entry['text']}"
        for entry in values
    )


# ---------------------------------------------------------
# Variablenübersicht
# ---------------------------------------------------------

def export_variables(survey, wave=None):

    if wave is not None and wave.survey_id != survey.pk:
        raise ExportError(
            "Die Befragtengruppe gehört nicht "
            "zur ausgewählten Befragung."
        )

    # Relevante Befragtengruppen
    waves = Wave.objects.filter(
        survey=survey,
    ).order_by(
        "cycle",
        "instrument",
        "id",
    )

    if wave is not None:
        waves = waves.filter(pk=wave.pk)

    # Variablen und zugehörige Wertelabelcontainer laden
    variables = (
        Variable.objects
        .filter(waves__in=waves)
        .distinct()
        .select_related("vallab")
        .prefetch_related(
            Prefetch(
                "waves",
                queryset=waves,
                to_attr="export_waves",
            )
        )
        .order_by("varname")
    )

    # Excel-Zeilen vorbereiten
    rows = []

    for variable in variables:

        vallab = variable.vallab

        wave_labels = [
            f"{w.cycle} ({w.instrument})"
            for w in variable.export_waves
        ]

        rows.append(
            (
                variable.varname,
                variable.varlab or "",
                vallab.vallabname if vallab else "",
                format_value_labels(vallab),
                ", ".join(wave_labels),
            )
        )

    # Arbeitsmappe erstellen
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Variablen"

    write_table(
        worksheet=worksheet,
        headers=[
            "Variablenname",
            "Variablenlabel",
            "Wertelabelcontainer",
            "Wertelabel",
            "Befragtengruppen",
        ],
        rows=rows,
        column_widths=[
            25, 55, 30, 55, 45,
        ],
    )

    # Dateinamen erzeugen
    survey_name = (
        slugify(survey.name)
        or f"survey-{survey.pk}"
    )

    filename = f"variablenuebersicht_{survey_name}"

    if wave is not None:

        wave_name = (
            slugify(f"{wave.cycle}-{wave.instrument}")
            or f"wave-{wave.pk}"
        )

        filename += f"_{wave_name}"

    filename += ".xlsx"

    return workbook_response(workbook, filename)