"""Unit tests for audio storage backend and upload validation."""

import io
import uuid
from pathlib import Path

import pytest
from fastapi import HTTPException, UploadFile, status
from starlette.datastructures import Headers

from voiceguard.core.config import Settings
from voiceguard.services.storage import LocalAudioStorageBackend, validate_and_read_audio


def test_local_storage_saves_and_deletes_without_user_filename(tmp_path: Path) -> None:
    backend = LocalAudioStorageBackend(tmp_path)
    call_id = uuid.uuid4()
    stored = backend.save(
        call_id=call_id, extension=".wav", data=b"RIFFdata", media_type="audio/wav"
    )

    assert stored.storage_backend == "local_fs"
    assert stored.size_bytes == 8
    assert stored.storage_key.startswith(f"{call_id}/")
    saved_file = tmp_path / stored.storage_key
    assert saved_file.is_file()

    backend.delete(stored.storage_key)
    assert not saved_file.exists()


@pytest.mark.parametrize(
    ("filename", "content_type", "data", "expected_status"),
    [
        ("../../etc/passwd.wav", "audio/wav", b"RIFF1234", status.HTTP_422_UNPROCESSABLE_ENTITY),
        ("dir/test.wav", "audio/wav", b"RIFF1234", status.HTTP_422_UNPROCESSABLE_ENTITY),
        ("script.exe", "application/octet-stream", b"MZ", status.HTTP_415_UNSUPPORTED_MEDIA_TYPE),
        ("mismatch.wav", "audio/mpeg", b"RIFF1234", status.HTTP_415_UNSUPPORTED_MEDIA_TYPE),
        ("empty.wav", "audio/wav", b"", status.HTTP_422_UNPROCESSABLE_ENTITY),
        ("huge.wav", "audio/wav", b"x" * 2048, status.HTTP_413_REQUEST_ENTITY_TOO_LARGE),
    ],
)
def test_audio_validation_rejects_invalid_uploads(
    tmp_path: Path,
    filename: str,
    content_type: str,
    data: bytes,
    expected_status: int,
) -> None:
    import asyncio

    settings = Settings(audio_storage_dir=str(tmp_path), max_audio_bytes=1024)
    upload = UploadFile(
        file=io.BytesIO(data),
        filename=filename,
        headers=Headers({"content-type": content_type}),
    )

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(validate_and_read_audio(upload, settings))

    assert exc_info.value.status_code == expected_status
