from django.db.models import Prefetch
from django.utils.text import slugify

from openpyxl import Workbook

from questions.formatting import strip_pv_formatting
from waves.models import Wave

from .excel import ExportError, write_table, workbook_response
from .question_exports import format_question_entries
from .variable_exports import format_value_labels


# ---------------------------------------------------------
# Befragungsübergreifende Verwendung
# ---------------------------------------------------------

def with_export_waves(queryset):

    return queryset.prefetch_related(
        Prefetch(
            "waves",
            queryset=(
                Wave.objects
                .select_related("survey")
                .order_by(
                    "survey__name",
                    "cycle",
                    "instrument",
                    "id",
                )
            ),
            to_attr="export_waves",
        )
    )


def format_wave_usage(waves):

    labels = []

    for wave in waves:

        survey_name = (
            wave.survey.name
            if wave.survey
            else "Ohne Befragung"
        )

        labels.append(
            f"{survey_name} – "
            f"{wave.cycle} ({wave.instrument})"
        )

    return "; ".join(labels)


# ---------------------------------------------------------
# Gespeicherte Seiten
# ---------------------------------------------------------

def bookmark_page_rows(bookmark):

    pages = with_export_waves(
        bookmark.pages.order_by("pagename", "pk")
    )

    return [
        (
            page.pk,
            page.pagename,
            page.get_questionnaire_part_display(),
            strip_pv_formatting(page.page_heading),
            strip_pv_formatting(page.introduction),
            format_wave_usage(page.export_waves),
        )
        for page in pages
    ]


# ---------------------------------------------------------
# Gespeicherte Fragen
# ---------------------------------------------------------

def bookmark_question_rows(bookmark):

    questions = with_export_waves(
        bookmark.questions.order_by("pk")
    )

    return [
        (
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
            format_wave_usage(question.export_waves),
        )
        for question in questions
    ]


# ---------------------------------------------------------
# Gespeicherte Variablen
# ---------------------------------------------------------

def bookmark_variable_rows(bookmark):

    variables = with_export_waves(
        bookmark.variables
        .select_related("vallab")
        .order_by("varname")
    )

    return [
        (
            variable.varname,
            variable.varlab or "",
            variable.vallab.vallabname if variable.vallab else "",
            format_value_labels(variable.vallab),
            format_wave_usage(variable.export_waves),
        )
        for variable in variables
    ]


# ---------------------------------------------------------
# Definition der verfügbaren Tabellenblätter
# ---------------------------------------------------------

BOOKMARK_SHEETS = {
    "pages": {
        "title": "Seiten",
        "headers": [
            "Seiten-ID",
            "Seitenname",
            "Fragebogenteil",
            "Überschrift",
            "Einleitung",
            "Verwendung",
        ],
        "widths": [15, 30, 18, 45, 70, 60],
        "rows": bookmark_page_rows,
    },

    "questions": {
        "title": "Fragen",
        "headers": [
            "Fragen-ID",
            "Fragetext",
            "Fragetyp",
            "Sonstiger Fragetyp",
            "Instruktion",
            "Itemstamm",
            "Items",
            "Antwortoptionen",
            "Verwendung",
        ],
        "widths": [
            15, 70, 32, 30, 45,
            45, 55, 55, 60,
        ],
        "rows": bookmark_question_rows,
    },

    "variables": {
        "title": "Variablen",
        "headers": [
            "Variablenname",
            "Variablenlabel",
            "Wertelabelcontainer",
            "Wertelabels",
            "Verwendung",
        ],
        "widths": [25, 55, 30, 55, 60],
        "rows": bookmark_variable_rows,
    },
}



# ---------------------------------------------------------
# Merkliste exportieren
# ---------------------------------------------------------

def export_bookmark(bookmark, export_type):

    if export_type == "all":
        selected_types = list(BOOKMARK_SHEETS)

    elif export_type in BOOKMARK_SHEETS:
        selected_types = [export_type]

    else:
        raise ExportError("Ungültiger Exporttyp.")

    # Neue Arbeitsmappe ohne leeres Standardtabellenblatt
    workbook = Workbook()
    workbook.remove(workbook.active)

    # Tabellenblätter entsprechend der Auswahl erzeugen
    for kind in selected_types:

        config = BOOKMARK_SHEETS[kind]
        rows = config["rows"](bookmark)

        if not rows:
            continue

        worksheet = workbook.create_sheet(
            title=config["title"]
        )

        write_table(
            worksheet=worksheet,
            headers=config["headers"],
            rows=rows,
            column_widths=config["widths"],
        )

    # Leere Exporte verhindern
    if not workbook.worksheets:
        raise ExportError(
            "Die Merkliste enthält keine Elemente "
            "des ausgewählten Typs."
        )

    # Dateinamen erzeugen
    list_name = (
        slugify(bookmark.name)
        or f"liste-{bookmark.pk}"
    )

    filename = f"merkliste_{list_name}"

    if export_type != "all":
        filename += (
            f"_{BOOKMARK_SHEETS[export_type]['title'].lower()}"
        )

    filename += ".xlsx"

    return workbook_response(workbook, filename)