"""Excel (.xlsx/.xlsm) file importer for the Universal Import Layer."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import openpyxl

from app import config
from app.importers.base import DEFAULT_FIELD_MAPPING, BaseImporter
from app.importers.file_limits import validate_excel_archive


class ExcelImporter(BaseImporter):
    """Import products from an Excel workbook."""

    @classmethod
    def can_handle(cls, source: str | Path) -> bool:
        return Path(source).suffix.lower() in (".xlsx", ".xlsm")

    def validate(self, source: str | Path) -> list[str]:
        p = Path(source)
        if not p.exists():
            return [f"File not found: {p}"]
        if not p.is_file():
            return [f"Not a file: {p}"]
        return []

    def extract(self, source: str | Path) -> list[dict[str, Any]]:
        validate_excel_archive(Path(source))
        wb = openpyxl.load_workbook(source, read_only=True, data_only=True)
        try:
            ws = wb.active
            if ws is None:
                return []
            if ws.max_column is not None and ws.max_column > config.IMPORT_MAX_COLUMNS:
                raise ValueError("В Excel-файле слишком много колонок")
            if ws.max_row is not None and ws.max_row > config.IMPORT_MAX_ROWS + 1:
                raise ValueError("В Excel-файле слишком много строк")
            rows_iter = ws.iter_rows(max_col=ws.max_column or config.IMPORT_MAX_COLUMNS, values_only=True)
            header_raw = next(rows_iter, None)
            if not header_raw:
                return []
            headers = [str(h).strip().lower() if h is not None else f"col_{i}" for i, h in enumerate(header_raw)]
            rows: list[dict[str, Any]] = []
            for index, row in enumerate(rows_iter, start=1):
                if index > config.IMPORT_MAX_ROWS:
                    raise ValueError("В Excel-файле слишком много строк")
                if any(len(str(value or "")) > config.IMPORT_MAX_CELL_CHARS for value in row):
                    raise ValueError("Слишком длинное значение в Excel")
                row_dict = {headers[i]: row[i] for i in range(min(len(headers), len(row))) if row[i] is not None}
                if row_dict:
                    rows.append(row_dict)
            return rows
        finally:
            wb.close()

    def field_mapping(self) -> dict[str, str]:
        return DEFAULT_FIELD_MAPPING
