"""Common resource limits for uploaded/imported CSV and Excel files."""

from pathlib import Path
from zipfile import ZipFile, is_zipfile

from app import config


def validate_file_bytes(path: Path) -> None:
    if path.stat().st_size > config.IMPORT_MAX_FILE_BYTES:
        raise ValueError("Файл слишком большой для безопасного импорта")


def validate_excel_archive(path: Path) -> None:
    validate_file_bytes(path)
    if not is_zipfile(path):
        raise ValueError("Файл не похож на корректный XLSX/XLSM")
    with ZipFile(path) as archive:
        infos = archive.infolist()
        if len(infos) > 10_000:
            raise ValueError("Слишком много объектов в Excel-файле")
        compressed = sum(info.compress_size for info in infos)
        expanded = sum(info.file_size for info in infos)
        if expanded > config.IMPORT_MAX_ZIP_UNCOMPRESSED_BYTES:
            raise ValueError("Excel-файл слишком большой после распаковки")
        if expanded and (not compressed or expanded / compressed > config.IMPORT_MAX_ZIP_COMPRESSION_RATIO):
            raise ValueError("Excel-файл выглядит как ZIP-bomb и отклонён")
