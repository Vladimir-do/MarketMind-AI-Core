"""Resource bounds and persisted source integrity."""

from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from starlette.datastructures import UploadFile


@pytest.mark.asyncio
async def test_chunked_reader_exact_limit_and_overflow(monkeypatch):
    from app import config
    from app.web.uploads import UploadTooLargeError, read_upload

    monkeypatch.setattr(config, "IMPORT_MAX_FILE_BYTES", 8)
    assert await read_upload(UploadFile(BytesIO(b"a" * 8))) == b"a" * 8
    for size in (None, 9):
        with pytest.raises(UploadTooLargeError):
            await read_upload(UploadFile(BytesIO(b"a" * 9), size=size))


def test_stored_file_revalidation(monkeypatch, tmp_path):
    from app.workspace import files

    monkeypatch.setattr(files, "MARKETMIND_WORKSPACE_DIR", tmp_path)
    monkeypatch.setattr(files, "IMPORT_MAX_FILE_BYTES", 64)
    stored = files.store_source_file("project", "test.csv", b"name,price\nA,1\n")

    def reopen(**overrides):
        args = {
            "original_filename": stored.original_filename,
            "sha256": stored.sha256,
            "size_bytes": stored.size_bytes,
            "file_format": stored.file_format,
        }
        args.update(overrides)
        return files.stored_source_file("project", stored.relative_path, **args)

    assert reopen().sha256 == stored.sha256
    for overrides in ({"size_bytes": 1}, {"sha256": "0" * 64}, {"file_format": "xlsx"}):
        with pytest.raises(files.WorkspaceError):
            reopen(**overrides)
    stored.absolute_path.write_bytes(b"x" * 100)
    with pytest.raises(files.WorkspaceError):
        reopen()
    stored.absolute_path.write_bytes(b"x" * stored.size_bytes)
    with pytest.raises(files.WorkspaceError):
        reopen()

    export = files.project_root("project") / "export.csv"
    export.write_bytes(b"x")
    with pytest.raises(files.WorkspaceError):
        files.stored_source_file(
            "project", "export.csv", original_filename="export.csv", sha256="0" * 64, size_bytes=1, file_format="csv"
        )


def test_zip_expansion_limit_applies_to_legacy_excel(monkeypatch, tmp_path):
    from app import config
    from app.importers.excel_importer import ExcelImporter

    monkeypatch.setattr(config, "IMPORT_MAX_ZIP_UNCOMPRESSED_BYTES", 1024)
    path = tmp_path / "oversized.xlsx"
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("sheet.xml", b"a" * 2048)
    result = ExcelImporter().import_data(path)
    assert not result.products
    assert "распаковки" in result.errors[0].message


def test_legacy_csv_row_limit(monkeypatch, tmp_path):
    from app import config
    from app.importers.csv_importer import CsvImporter

    monkeypatch.setattr(config, "IMPORT_MAX_ROWS", 2)
    path = tmp_path / "oversized.csv"
    path.write_text("name,price\na,1\nb,2\nc,3\n", encoding="utf-8")
    result = CsvImporter().import_data(path)
    assert not result.products
    assert "много строк" in result.errors[0].message
