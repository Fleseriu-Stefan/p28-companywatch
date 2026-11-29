import re
from contextlib import suppress
from datetime import date
from tempfile import TemporaryFile
from typing import Annotated, BinaryIO

from fastapi import Depends
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from app.api.onrc_models import Company

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
EXCEL_DATA_ROWS = 1_048_575  # Allow one header row on each worksheet.
INVALID_XML_TEXT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
XLSX_COLUMNS = {
    "euid": ("EUID", 32),
    "cui": ("CUI", 14),
    "registration": ("Nr. înmatriculare", 24),
    "name": ("Denumire", 45),
    "legal_form": ("Formă juridică", 20),
    "county": ("Județ", 12),
    "locality": ("Localitate", 28),
    "registration_date": ("Data înmatriculării", 24),
}


def workbook_file():
    with TemporaryFile() as output:
        yield output


WorkbookFile = Annotated[BinaryIO, Depends(workbook_file)]


def xlsx_cell(sheet, value):
    if isinstance(value, date):
        cell = WriteOnlyCell(sheet, value=value)
        cell.number_format = "dd.mm.yyyy"
        return cell
    if not isinstance(value, str):
        return value
    cell = WriteOnlyCell(sheet, value=INVALID_XML_TEXT.sub("\ufffd", value))
    # Force every text value to remain a string, including formulas and Excel error tokens.
    cell.data_type = "s"
    return cell


def xlsx_sheet(workbook):
    sheet = workbook.create_sheet("Companii")
    sheet.freeze_panes = "A2"
    header = []
    bold = Font(bold=True)
    for index, (label, width) in enumerate(XLSX_COLUMNS.values(), start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
        cell = WriteOnlyCell(sheet, value=label)
        cell.font = bold
        header.append(cell)
    sheet.append(header)
    return sheet


def xlsx_chunks(result, output):
    workbook = Workbook(write_only=True)
    try:
        with result:
            sheet = xlsx_sheet(workbook)
            for index, row in enumerate(result.mappings()):
                if index and index % EXCEL_DATA_ROWS == 0:
                    sheet = xlsx_sheet(workbook)
                company = Company.model_validate(row)
                sheet.append([xlsx_cell(sheet, getattr(company, field)) for field in XLSX_COLUMNS])
        workbook.save(output)
    except BaseException:
        # A successful openpyxl save deletes the worksheet XML scratch files.
        # Close and remove each remaining file when reading a result or saving fails.
        for sheet in workbook.worksheets:
            if sheet._writer is not None:
                if not sheet.closed:
                    with suppress(Exception):
                        sheet.close()
                with suppress(OSError, ValueError):
                    sheet._writer.cleanup()
        raise
    output.seek(0)
    return iter(lambda: output.read(64 * 1024), b"")
