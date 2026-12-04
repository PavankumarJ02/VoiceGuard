"""Audio storage abstraction and strict upload validation."""

import hashlib
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol

from fastapi import HTTPException, UploadFile, status

from voiceguard.core.config import Settings

EXTENSION_MIME_MAP: dict[str, set[str]] = {
    ".wav": {"audio/wav", "audio/x-wav", "audio/wave"},
    ".mp3": {"audio/mpeg", "audio/mp3"},
    ".m4a": {"audio/mp4", "audio/m4a"},
    ".ogg": {"audio/ogg"},
    ".flac": {"audio/flac"},
    ".webm": {"audio/webm"},
}


@dataclass(frozen=True)
class StoredAudio:
    """Result returned by an AudioStorageBackend."""

    storage_backend: str
    storage_key: str
    checksum_sha256: str
    size_bytes: int
    media_type: str


class AudioStorageBackend(Protocol):
    """Storage interface for raw audio outside PostgreSQL."""

    backend_name: str

    def save(
        self,
        call_id: uuid.UUID,
        extension: str,
        data: bytes,
        media_type: str,
    ) -> StoredAudio:
        """Persist raw audio bytes and return secure metadata reference."""

    def read(self, storage_key: str) -> bytes:
        """Read stored audio bytes for a given storage key."""

    def delete(self, storage_key: str) -> None:
        """Remove stored audio object on rollback or cleanup."""


class LocalAudioStorageBackend:
    """Local-development filesystem storage backend with path-traversal protection."""

    backend_name = "local_fs"

    def __init__(self, base_dir: str | Path) -> None:
        self._base_dir = Path(base_dir).resolve()
        self._base_dir.mkdir(parents=True, exist_ok=True)

    def save(
        self,
        call_id: uuid.UUID,
        extension: str,
        data: bytes,
        media_type: str,
    ) -> StoredAudio:
        safe_ext = extension.lower()
        if not safe_ext.startswith(".") or "/" in safe_ext or "\\" in safe_ext or ".." in safe_ext:
            raise ValueError("Invalid audio extension.")

        relative_key = PurePosixPath(str(call_id)) / f"{uuid.uuid4().hex}{safe_ext}"
        target_path = (self._base_dir / relative_key).resolve()
        if not target_path.is_relative_to(self._base_dir):
            raise ValueError("Resolved storage path escapes base directory.")

        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_bytes(data)

        checksum = hashlib.sha256(data).hexdigest()
        return StoredAudio(
            storage_backend=self.backend_name,
            storage_key=relative_key.as_posix(),
            checksum_sha256=checksum,
            size_bytes=len(data),
            media_type=media_type,
        )

    def read(self, storage_key: str) -> bytes:
        target_path = (self._base_dir / storage_key).resolve()
        if not target_path.is_relative_to(self._base_dir):
            raise ValueError("Resolved storage path escapes base directory.")
        if not target_path.is_file():
            raise FileNotFoundError("Stored audio object not found.")
        return target_path.read_bytes()

    def delete(self, storage_key: str) -> None:
        target_path = (self._base_dir / storage_key).resolve()
        if target_path.is_relative_to(self._base_dir) and target_path.is_file():
            target_path.unlink()


def _validate_filename_and_extension(filename: str | None, settings: Settings) -> str:
    if not filename or "\x00" in filename:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Missing or invalid audio filename.",
        )
    if ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid filename: path traversal characters are not permitted.",
        )

    ext = Path(filename).suffix.lower()
    if not ext or ext not in settings.allowed_audio_extensions_set:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported audio file extension '{ext or 'none'}'.",
        )
    return ext


def _validate_mime_type(content_type: str | None, ext: str, settings: Settings) -> str:
    media_type = (content_type or "").split(";")[0].strip().lower()
    if not media_type or media_type not in settings.allowed_audio_mime_types_set:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=f"Unsupported audio media type '{media_type or 'unknown'}'.",
        )

    expected_mimes = EXTENSION_MIME_MAP.get(ext, set())
    if expected_mimes and media_type not in expected_mimes:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Audio media type does not match file extension.",
        )
    return media_type


async def validate_and_read_audio(
    upload: UploadFile,
    settings: Settings,
) -> tuple[bytes, str, str]:
    """Validate uploaded audio filename, extension, MIME type, non-empty content, and max size."""
    ext = _validate_filename_and_extension(upload.filename, settings)
    media_type = _validate_mime_type(upload.content_type, ext, settings)

    max_bytes = settings.max_audio_bytes
    chunks: list[bytes] = []
    total_size = 0
    chunk_size = 1024 * 1024

    while True:
        chunk = await upload.read(chunk_size)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Audio file exceeds maximum allowed size of {max_bytes} bytes.",
            )
        chunks.append(chunk)

    data = b"".join(chunks)
    if not data:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Uploaded audio file is empty.",
        )

    return data, ext, media_type
