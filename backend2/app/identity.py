from __future__ import annotations

from functools import lru_cache
from threading import Lock
from typing import TYPE_CHECKING, Sequence

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, UploadFile

from app.config import get_settings
from app.models import User

if TYPE_CHECKING:
    import numpy as np

MAX_IMAGE_BYTES = 6 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}


@lru_cache
def _cipher() -> Fernet:
    key = get_settings().face_encryption_key
    if key is None:
        raise HTTPException(status_code=503, detail="FACE_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(key.get_secret_value().encode())
    except (ValueError, TypeError) as error:
        raise HTTPException(
            status_code=503, detail="FACE_ENCRYPTION_KEY is not a valid Fernet key"
        ) from error


async def read_image_upload(upload: UploadFile) -> bytes:
    if upload.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=415, detail="Upload a JPEG, PNG, or WebP image")
    image_bytes = await upload.read(MAX_IMAGE_BYTES + 1)
    if not image_bytes:
        raise HTTPException(status_code=400, detail="The uploaded image is empty")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image size must not exceed 6 MB")
    return image_bytes


class FaceRecognitionProvider:
    def __init__(self) -> None:
        self.lock = Lock()
        self.analysis = None

    def _ensure_analysis(self) -> None:
        if self.analysis is not None:
            return

        with self.lock:
            if self.analysis is not None:
                return

            try:
                from insightface.app import FaceAnalysis

                settings = get_settings()
                analysis = FaceAnalysis(
                    name=settings.face_model_name,
                    root=settings.face_model_root,
                    providers=["CPUExecutionProvider"],
                )
                analysis.prepare(ctx_id=-1, det_size=(320, 320))
                self.analysis = analysis
            except ImportError as error:
                raise HTTPException(
                    status_code=503,
                    detail="Face recognition dependencies are not installed; install backend2/requirements-face.txt",
                ) from error
            except Exception as error:
                raise HTTPException(
                    status_code=503,
                    detail="Face recognition model could not be initialized",
                ) from error

    def embedding(self, image_bytes: bytes) -> np.ndarray:
        import cv2
        import numpy as np

        self._ensure_analysis()
        image = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None or image.size == 0:
            raise HTTPException(status_code=400, detail="Uploaded image is not a valid image")
        if image.shape[0] > 4096 or image.shape[1] > 4096:
            raise HTTPException(status_code=413, detail="Image dimensions must not exceed 4096 pixels")
        with self.lock:
            faces = self.analysis.get(image)
        if not faces:
            raise HTTPException(status_code=422, detail="No face was found in the image")
        if len(faces) != 1:
            raise HTTPException(status_code=422, detail="Exactly one face must be visible")
        if float(faces[0].det_score) < 0.7:
            raise HTTPException(status_code=422, detail="Face image is too blurry or poorly lit")
        embedding = np.asarray(faces[0].normed_embedding, dtype=np.float32)
        norm = float(np.linalg.norm(embedding))
        if not np.isfinite(norm) or norm == 0:
            raise HTTPException(status_code=422, detail="Face embedding could not be calculated")
        return embedding / norm

    def encrypt_embedding(self, embedding: np.ndarray) -> bytes:
        import numpy as np

        return _cipher().encrypt(np.asarray(embedding, dtype=np.float32).tobytes())

    def _decrypt_embedding(self, encrypted: bytes) -> np.ndarray:
        import numpy as np

        try:
            embedding = np.frombuffer(_cipher().decrypt(encrypted), dtype=np.float32)
        except (InvalidToken, ValueError) as error:
            raise HTTPException(
                status_code=500, detail="A stored face embedding could not be decrypted"
            ) from error
        norm = float(np.linalg.norm(embedding))
        if embedding.size == 0 or not np.isfinite(norm) or norm == 0:
            raise HTTPException(status_code=500, detail="A stored face embedding is invalid")
        return embedding / norm

    def recognize(self, image_bytes: bytes, employees: Sequence[User]) -> User | None:
        import numpy as np

        presented = self.embedding(image_bytes)
        best_employee = None
        best_similarity = -1.0
        for employee in employees:
            if employee.face_embedding is None:
                continue
            expected = self._decrypt_embedding(employee.face_embedding)
            if expected.shape != presented.shape:
                raise HTTPException(
                    status_code=500, detail="A stored face embedding has an incompatible format"
                )
            similarity = float(np.dot(expected, presented))
            if similarity > best_similarity:
                best_employee = employee
                best_similarity = similarity
        if best_similarity < get_settings().face_match_threshold:
            return None
        return best_employee


_face_provider: FaceRecognitionProvider | None = None
_face_provider_lock = Lock()


def get_face_provider() -> FaceRecognitionProvider:
    global _face_provider
    if _face_provider is not None:
        return _face_provider

    with _face_provider_lock:
        if _face_provider is None:
            try:
                _face_provider = FaceRecognitionProvider()
            except ImportError as error:
                raise HTTPException(
                    status_code=503,
                    detail="Face recognition dependencies are not installed; install backend2/requirements-face.txt",
                ) from error
    return _face_provider
