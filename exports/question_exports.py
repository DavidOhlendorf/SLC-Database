from django.utils.text import slugify

from openpyxl import Workbook

from questions.formatting import strip_pv_formatting
from waves.models import WaveQuestion

from .excel import write_table, workbook_response


# ---------------------------------------------------------
# Kompakte Fragenübersicht
# ---------------------------------------------------------

def export_questions_compact(survey, wave=None):

    # Fragenverwendung innerhalb der ausgewählten Befragung
    queryset = WaveQuestion.objects.filter(
        wave__survey=survey,
    )

    # Optional auf eine Befragtengruppe beschränken
    if wave is not None:
        queryset = queryset.filter(wave=wave)

    records = queryset.order_by(
        "question_id",
        "wave__cycle",
        "wave__instrument",
        "wave_id",
    ).values_list(
        "question_id",
        "question__questiontext",
        "wave__cycle",
        "wave__instrument",
    )

    # Mehrfache Verwendung einer Frage zusammenfassen
    questions = {}

    for question_id, questiontext, cycle, instrument in records:

        if question_id not in questions:
            questions[question_id] = {
                "text": strip_pv_formatting(questiontext),
                "waves": [],
            }

        questions[question_id]["waves"].append(
            f"{cycle} ({instrument})"
        )

    # Excel-Zeilen vorbereiten
    rows = [
        (
            question_id,
            data["text"],
            ", ".join(data["waves"]),
        )
        for question_id, data in questions.items()
    ]

    # Arbeitsmappe erstellen
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Fragen"

    write_table(
        worksheet=worksheet,
        headers=[
            "Fragen-ID",
            "Fragetext",
            "Befragtengruppen",
        ],
        rows=rows,
        column_widths=[15, 85, 50],
    )

    # Dateinamen erzeugen
    survey_name = slugify(survey.name) or f"survey-{survey.pk}"

    filename = f"fragenuebersicht_{survey_name}"

    if wave is not None:
        wave_name = slugify(
            f"{wave.cycle}-{wave.instrument}"
        ) or f"wave-{wave.pk}"

        filename += f"_{wave_name}"

    filename += ".xlsx"

    return workbook_response(workbook, filename)