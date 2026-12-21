from django.utils.text import slugify
from django.db.models import F

from openpyxl import Workbook
from collections import defaultdict

from .excel import ExportError, write_table, workbook_response

from questions.formatting import strip_pv_formatting
from waves.models import WaveQuestion
from pages.models import WavePageQuestion, WavePageWave
from variables.models import QuestionVariableWave




# ---------------------------------------------------------
# Formatierung von Items und Antwortoptionen
# ---------------------------------------------------------
def format_question_entries(entries, *, include_value=False):

    lines = []

    for entry in entries or []:

        def get_text(key):
            value = entry.get(key)
            return "" if value is None else str(value).strip()

        uid = get_text("uid")
        variable = get_text("variable")
        value = get_text("value")
        label = strip_pv_formatting(get_text("label"))

        prefix = uid

        if variable:
            prefix = f"{prefix} ({variable})".strip()

        parts = []

        if prefix:
            parts.append(prefix)

        if include_value and value != "":
            parts.append(value)

        if label:
            parts.append(label)

        if parts:
            lines.append(": ".join(parts))

    return "\n".join(lines)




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




# ---------------------------------------------------------
# Detaillierte Fragenübersicht
# ---------------------------------------------------------

def export_questions_detail(survey, wave):

    if wave is None or wave.survey_id != survey.pk:
        raise ExportError(
            "Es wurde keine gültige Befragtengruppe ausgewählt."
        )

    # -----------------------------------------------------
    # Fragen der ausgewählten Befragtengruppe
    # -----------------------------------------------------

    question_links = (
        WaveQuestion.objects
        .filter(wave=wave)
        .select_related("question")
        .order_by("question_id")
    )

    questions = {
        link.question_id: link.question
        for link in question_links
    }

    # -----------------------------------------------------
    # Seiten und Module in Fragebogenreihenfolge
    # -----------------------------------------------------

    page_links = list(
        WavePageWave.objects
        .filter(wave=wave)
        .select_related("page", "module")
        .order_by(
            F("module__sort_order").asc(nulls_first=True),
            "sort_order",
            "page__pagename",
            "id",
        )
    )

    page_ids = [
        link.page_id for link in page_links
    ]

    # -----------------------------------------------------
    # Fragen auf den Seiten dieser Befragtengruppe
    # -----------------------------------------------------

    page_question_links = (
        WavePageQuestion.objects
        .filter(
            wave_page_id__in=page_ids,
            waves=wave,
        )
        .order_by(
            "wave_page_id",
            "sort_order",
            "id",
        )
        .values_list(
            "wave_page_id",
            "question_id",
        )
    )

    questions_by_page = defaultdict(list)

    for page_id, question_id in page_question_links:

        if question_id in questions:
            questions_by_page[page_id].append(question_id)

    # -----------------------------------------------------
    # Seitenkontext je Frage zusammenfassen
    # -----------------------------------------------------

    question_contexts = {}

    for link in page_links:

        page = link.page

        module_name = (
            link.module.name
            if link.module
            else "Ohne Modul"
        )

        for question_id in questions_by_page[page.pk]:

            context = question_contexts.setdefault(
                question_id,
                {
                    "pages": [],
                    "modules": [],
                    "parts": [],
                },
            )

            context["pages"].append(page.pagename)
            context["modules"].append(module_name)
            context["parts"].append(
                page.get_questionnaire_part_display()
            )

    # -----------------------------------------------------
    # Variablen im konkreten Befragungskontext
    # -----------------------------------------------------

    variable_links = (
        QuestionVariableWave.objects
        .filter(
            wave=wave,
            question_id__in=questions.keys(),
        )
        .order_by("variable__varname")
        .values_list(
            "question_id",
            "variable__varname",
        )
    )

    variables_by_question = defaultdict(list)

    for question_id, varname in variable_links:
        variables_by_question[question_id].append(varname)

    # -----------------------------------------------------
    # Sortierung der Fragen
    # -----------------------------------------------------

    ordered_question_ids = list(question_contexts)

    # Fragen ohne Seitenzuordnung ebenfalls exportieren.
    ordered_question_ids.extend(
        question_id
        for question_id in questions
        if question_id not in question_contexts
    )

    # -----------------------------------------------------
    # Excel-Zeilen erzeugen
    # -----------------------------------------------------

    rows = []

    for question_id in ordered_question_ids:

        question = questions[question_id]

        context = question_contexts.get(
            question_id,
            {
                "pages": [],
                "modules": [],
                "parts": [],
            },
        )

        rows.append(
            (
                ", ".join(dict.fromkeys(context["parts"])),
                ", ".join(dict.fromkeys(context["pages"])),
                ", ".join(dict.fromkeys(context["modules"])),
                question.pk,
                strip_pv_formatting(question.questiontext),
                question.get_question_type_display(),
                question.question_type_other,
                strip_pv_formatting(question.instruction),
                strip_pv_formatting(question.item_stem),
                format_question_entries(question.items),
                format_question_entries(
                    question.answer_options,
                    include_value=True,
                ),
                ", ".join(variables_by_question[question_id]),
            )
        )

    # -----------------------------------------------------
    # Arbeitsmappe erstellen
    # -----------------------------------------------------

    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = "Fragen"

    write_table(
        worksheet=worksheet,
        headers=[
            "Fragebogenteil",
            "Seitenname",
            "Modul",
            "Fragen-ID",
            "Fragetext",
            "Fragetyp",
            "Sonstiger Fragetyp",
            "Instruktion",
            "Itemstamm",
            "Items",
            "Antwortoptionen",
            "Variablen",
        ],
        rows=rows,
        column_widths=[
            18, 30, 30, 15, 70, 32, 30,
            45, 45, 55, 55, 40,
        ],
    )

    # -----------------------------------------------------
    # Dateinamen erzeugen
    # -----------------------------------------------------

    survey_name = (
        slugify(survey.name)
        or f"survey-{survey.pk}"
    )

    wave_name = (
        slugify(f"{wave.cycle}-{wave.instrument}")
        or f"wave-{wave.pk}"
    )

    filename = (
        f"fragenuebersicht_detailliert_"
        f"{survey_name}_{wave_name}.xlsx"
    )

    return workbook_response(workbook, filename)