"""Bound the bytes read from a parsed multipart file."""

from fastapi import UploadFile

from app import config

UPLOAD_CHUNK_BYTES = 64 * 1024


class UploadTooLargeError(ValueError):
    """The uploaded file exceeds the configured byte limit."""


async def read_upload(file: UploadFile) -> bytes:
    limit = config.IMPORT_MAX_FILE_BYTES
    if limit <= 0 or (file.size is not None and file.size > limit):
        raise UploadTooLargeError("Файл слишком большой для безопасного импорта")
    content = bytearray()
    while chunk := await file.read(min(UPLOAD_CHUNK_BYTES, limit - len(content) + 1)):
        if len(content) + len(chunk) > limit:
            raise UploadTooLargeError("Файл слишком большой для безопасного импорта")
        content.extend(chunk)
    return bytes(content)
