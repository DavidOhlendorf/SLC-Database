from io import BytesIO

from django.http import FileResponse

from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import IllegalCharacterError


class ExportError(Exception):
    pass


def write_table(worksheet, headers, rows, column_widths):
    """
    Schreibt eine Tabelle mit einheitlicher Formatierung
    in ein Excel-Tabellenblatt.
    """

    header_fill = PatternFill(
        fill_type="solid",
        fgColor="334155",
    )

    header_font = Font(
        bold=True,
        color="FFFFFF",
    )

    cell_alignment = Alignment(
        vertical="top",
        wrap_text=True,
    )

    # Kopfzeile
    worksheet.append(headers)

    for cell in worksheet[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = cell_alignment

    # Datenzeilen
    for row_index, row in enumerate(rows, start=2):

        for column_index, value in enumerate(row, start=1):

            if isinstance(value, str) and len(value) > 32767:
                raise ExportError(
                    f"Der Inhalt in Zeile {row_index}, "
                    f"Spalte {column_index} ist zu lang für Excel."
                )

            try:
                cell = worksheet.cell(
                    row=row_index,
                    column=column_index,
                    value=value,
                )
            except IllegalCharacterError as exc:
                raise ExportError(
                    f"Unzulässiges Zeichen in Zeile {row_index}, "
                    f"Spalte {column_index}."
                ) from exc

            # Texte explizit als Text speichern,
            # niemals als Excel-Formeln interpretieren.
            if isinstance(value, str):
                cell.data_type = "s"

            cell.alignment = cell_alignment

    # Spaltenbreiten
    for index, width in enumerate(column_widths, start=1):
        worksheet.column_dimensions[
            get_column_letter(index)
        ].width = width

    # Tabellenkopf fixieren und Excel-Filter aktivieren
    worksheet.freeze_panes = "A2"
    worksheet.auto_filter.ref = worksheet.dimensions


def workbook_response(workbook, filename):
    """
    Erzeugt einen direkten Download der Excel-Arbeitsmappe,
    ohne die Datei auf dem Server zu speichern.
    """

    buffer = BytesIO()
    workbook.save(buffer)
    buffer.seek(0)

    response = FileResponse(
        buffer,
        as_attachment=True,
        filename=filename,
        content_type=(
            "application/vnd.openxmlformats-officedocument"
            ".spreadsheetml.sheet"
        ),
    )

    response["Cache-Control"] = "private, no-store"

    return response