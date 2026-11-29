import re
from contextlib import suppress
from tempfile import TemporaryFile
from typing import Annotated, BinaryIO

from fastapi import Depends
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell

from app.api.onrc_models import Company

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
EXCEL_DATA_ROWS = 1_048_575  # Allow one header row on each worksheet.
INVALID_XML_TEXT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def workbook_file():
    with TemporaryFile() as output:
        yield output


WorkbookFile = Annotated[BinaryIO, Depends(workbook_file)]


def xlsx_cell(sheet, value):
    if not isinstance(value, str):
        return value
    cell = WriteOnlyCell(sheet, value=INVALID_XML_TEXT.sub("\ufffd", value))
    # Force every text value to remain a string, including formulas and Excel error tokens.
    cell.data_type = "s"
    return cell


def xlsx_chunks(result, output):
    workbook = Workbook(write_only=True)
    try:
        with result:
            sheet = workbook.create_sheet("Companii")
            sheet.append(list(Company.model_fields))
            for index, row in enumerate(result.mappings()):
                if index and index % EXCEL_DATA_ROWS == 0:
                    sheet = workbook.create_sheet("Companii")
                    sheet.append(list(Company.model_fields))
                company = Company.model_validate(row)
                sheet.append([xlsx_cell(sheet, value) for value in company.model_dump().values()])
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
