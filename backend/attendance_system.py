"""Attendance application with interchangeable identity sources."""

from __future__ import annotations

import importlib
import json
import logging
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Iterable, Iterator, Protocol


BACKEND_DIR = Path(__file__).resolve().parent
DEFAULT_EMPLOYEE_IMAGES = BACKEND_DIR / "known-faces"
DEFAULT_ATTENDANCE_FILE = BACKEND_DIR / "attendance.json"
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IdentityEvent:
    employee_id: str
    employee_name: str
    source: str
    occurred_at: datetime

    def __post_init__(self) -> None:
        if not self.employee_id.strip():
            raise ValueError("employee_id must not be empty")
        if not self.employee_name.strip():
            raise ValueError("employee_name must not be empty")
        if not self.source.strip():
            raise ValueError("source must not be empty")
        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("occurred_at must include a timezone")


class IdentitySource(Protocol):
    """Produces one event per identity scan or distinct face appearance."""

    def events(self) -> Iterable[IdentityEvent]:
        ...


class AttendanceAction(str, Enum):
    CHECK_IN = "check_in"
    CHECK_OUT = "check_out"
    ALREADY_COMPLETE = "already_complete"


@dataclass(frozen=True)
class AttendanceResult:
    action: AttendanceAction
    employee_id: str
    employee_name: str
    occurred_at: str


class JsonAttendanceStore:
    """Stores daily check-in and check-out records in an atomic JSON file."""

    def __init__(self, attendance_file: Path) -> None:
        self.attendance_file = attendance_file
        self.attendance_file.parent.mkdir(parents=True, exist_ok=True)
        if not self.attendance_file.exists():
            self._save_records([])

    def _load_records(self) -> list[dict[str, Any]]:
        if not self.attendance_file.exists():
            return []

        try:
            with self.attendance_file.open(encoding="utf-8") as file:
                records = json.load(file)
        except json.JSONDecodeError as error:
            raise ValueError(
                f"Attendance JSON is invalid: {self.attendance_file}"
            ) from error

        if not isinstance(records, list) or any(
            not isinstance(record, dict) for record in records
        ):
            raise ValueError(
                f"Attendance JSON must contain a list of records: "
                f"{self.attendance_file}"
            )
        return records

    def _save_records(self, records: list[dict[str, Any]]) -> None:
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.attendance_file.parent,
                prefix=f".{self.attendance_file.name}.",
                suffix=".tmp",
                delete=False,
            ) as file:
                temporary_path = Path(file.name)
                json.dump(records, file, indent=2)
                file.write("\n")
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary_path, self.attendance_file)
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()

    def record(self, event: IdentityEvent) -> AttendanceResult:
        local_time = event.occurred_at.astimezone()
        occurred_at = local_time.isoformat(timespec="seconds")
        work_date = local_time.date().isoformat()
        records = self._load_records()
        record = next(
            (
                item
                for item in records
                if item.get("employee_id") == event.employee_id
                and item.get("work_date") == work_date
            ),
            None,
        )

        if record is None:
            records.append(
                {
                    "employee_id": event.employee_id,
                    "employee_name": event.employee_name,
                    "work_date": work_date,
                    "check_in_at": occurred_at,
                    "check_out_at": None,
                    "check_in_source": event.source,
                    "check_out_source": None,
                }
            )
            action = AttendanceAction.CHECK_IN
            self._save_records(records)
        else:
            check_in_at = record.get("check_in_at")
            check_out_at = record.get("check_out_at")
            if not isinstance(check_in_at, str) or (
                check_out_at is not None and not isinstance(check_out_at, str)
            ):
                raise ValueError(
                    f"Attendance record has invalid timestamps for "
                    f"{event.employee_id} on {work_date}"
                )
            if check_out_at is None:
                if local_time < datetime.fromisoformat(check_in_at):
                    raise ValueError("check-out time cannot be earlier than check-in")
                record["check_out_at"] = occurred_at
                record["check_out_source"] = event.source
                action = AttendanceAction.CHECK_OUT
                self._save_records(records)
            else:
                action = AttendanceAction.ALREADY_COMPLETE

        return AttendanceResult(
            action=action,
            employee_id=event.employee_id,
            employee_name=event.employee_name,
            occurred_at=occurred_at,
        )


class FaceNetWebcamSource:
    """Recognizes enrolled faces with facenet-pytorch and emits arrival events."""

    def __init__(
        self,
        employee_images: Path = DEFAULT_EMPLOYEE_IMAGES,
        camera_index: int = 0,
        similarity_threshold: float = 0.4,
        min_detection_confidence: float = 0.5,
        rearm_seconds: float = 5.0,
        device_name: str = "auto",
    ) -> None:
        if not 0.0 <= similarity_threshold <= 1.0:
            raise ValueError("FACE_MATCH_THRESHOLD must be between 0 and 1")
        if not 0.0 <= min_detection_confidence <= 1.0:
            raise ValueError("FACE_DETECTION_CONFIDENCE must be between 0 and 1")
        if rearm_seconds < 0:
            raise ValueError("FACE_REARM_SECONDS must not be negative")

        try:
            import cv2
            import numpy as np
            import torch
            from facenet_pytorch import InceptionResnetV1, MTCNN
            from PIL import Image, UnidentifiedImageError
        except ImportError as error:
            raise RuntimeError(
                "Face mode requires the dependencies in backend/requirements.txt; "
                "install them before starting the webcam."
            ) from error

        self.cv2 = cv2
        self.np = np
        self.torch = torch
        self.image_class = Image
        self.unidentified_image_error = UnidentifiedImageError
        self.employee_images = employee_images
        self.camera_index = camera_index
        self.similarity_threshold = similarity_threshold
        self.min_detection_confidence = min_detection_confidence
        self.rearm_seconds = rearm_seconds

        if device_name == "auto":
            self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        elif device_name in {"cpu", "cuda"}:
            if device_name == "cuda" and not torch.cuda.is_available():
                raise RuntimeError("FACENET_DEVICE=cuda, but CUDA is unavailable")
            self.device = torch.device(device_name)
        else:
            raise ValueError("FACENET_DEVICE must be 'auto', 'cpu', or 'cuda'")

        self.detector = MTCNN(
            image_size=160,
            margin=14,
            keep_all=True,
            device=self.device,
        )
        self.embedder = InceptionResnetV1(pretrained="vggface2").eval().to(self.device)
        self.employee_embeddings = self._load_employee_embeddings()
        self.last_seen: dict[str, datetime] = {}
        logger.info(
            "Face match threshold %.2f; detection confidence threshold %.2f",
            self.similarity_threshold,
            self.min_detection_confidence,
        )

    def _load_employee_embeddings(self) -> dict[str, list[object]]:
        if not self.employee_images.is_dir():
            raise FileNotFoundError(
                f"Employee image folder does not exist: {self.employee_images}"
            )

        embeddings: dict[str, list[object]] = {}
        for image_path in sorted(self.employee_images.iterdir()):
            if image_path.suffix.lower() not in IMAGE_SUFFIXES:
                continue
            try:
                with self.image_class.open(image_path) as image_file:
                    image = image_file.convert("RGB")
            except (OSError, self.unidentified_image_error) as error:
                logger.warning("Skipping unreadable enrollment image %s: %s", image_path, error)
                continue

            faces = self.detector(image)
            if faces is None:
                logger.warning("No face found in enrollment image %s", image_path.name)
                continue
            if faces.ndim == 3:
                faces = faces.unsqueeze(0)
            if faces.shape[0] != 1:
                logger.warning(
                    "Expected one face in enrollment image %s; found %d",
                    image_path.name,
                    faces.shape[0],
                )
                continue

            employee_id = image_path.stem.partition("__")[0].strip()
            if not employee_id:
                logger.warning("Skipping image with an empty employee ID: %s", image_path)
                continue
            with self.torch.inference_mode():
                embedding = self.embedder(faces.to(self.device))[0]
            embeddings.setdefault(employee_id, []).append(
                embedding.detach().cpu().numpy()
            )

        if not embeddings:
            raise RuntimeError(
                f"No usable employee faces found in {self.employee_images}"
            )

        logger.info("Loaded faces for %d employees", len(embeddings))
        return embeddings

    def _match(self, embedding: object) -> tuple[str | None, float]:
        vector = embedding.detach().cpu().numpy()
        vector_norm = self.np.linalg.norm(vector)
        if vector_norm == 0:
            return None, -1.0
        vector = vector / vector_norm

        best_employee: str | None = None
        best_similarity = -1.0
        for employee_id, references in self.employee_embeddings.items():
            for reference in references:
                reference_norm = self.np.linalg.norm(reference)
                if reference_norm == 0:
                    continue
                similarity = float(
                    self.np.clip(
                        self.np.dot(vector, reference / reference_norm),
                        -1.0,
                        1.0,
                    )
                )
                if similarity > best_similarity:
                    best_employee = employee_id
                    best_similarity = similarity

        if best_similarity < self.similarity_threshold:
            return None, best_similarity
        return best_employee, best_similarity

    def events(self) -> Iterator[IdentityEvent]:
        capture = self.cv2.VideoCapture(self.camera_index)
        if not capture.isOpened():
            capture.release()
            raise RuntimeError(f"Cannot access webcam at index {self.camera_index}")

        logger.info("Webcam ready. Press Q to quit.")
        try:
            while True:
                success, frame = capture.read()
                if not success:
                    raise RuntimeError("Failed to capture a webcam frame")

                rgb_frame = self.cv2.cvtColor(frame, self.cv2.COLOR_BGR2RGB)
                boxes, probabilities = self.detector.detect(rgb_frame)
                frame_events: list[IdentityEvent] = []
                if boxes is not None and probabilities is not None:
                    face_crops = self.detector.extract(
                        rgb_frame, boxes, save_path=None
                    )
                    if face_crops is not None:
                        if face_crops.ndim == 3:
                            face_crops = face_crops.unsqueeze(0)
                        with self.torch.inference_mode():
                            live_embeddings = self.embedder(
                                face_crops.to(self.device)
                            )

                        for box, probability, embedding in zip(
                            boxes, probabilities, live_embeddings
                        ):
                            left, top, right, bottom = map(int, box)
                            color = (0, 0, 255)
                            label = "Unknown"
                            if (
                                probability is not None
                                and probability >= self.min_detection_confidence
                            ):
                                employee_id, similarity = self._match(embedding)
                                if employee_id is not None:
                                    label = f"{employee_id} ({similarity:.2f})"
                                    color = (0, 200, 0)
                                    now = datetime.now().astimezone()
                                    last_seen = self.last_seen.get(employee_id)
                                    if (
                                        last_seen is None
                                        or (now - last_seen).total_seconds()
                                        >= self.rearm_seconds
                                    ):
                                        frame_events.append(
                                            IdentityEvent(
                                                employee_id=employee_id,
                                                employee_name=employee_id,
                                                source="facenet_webcam",
                                                occurred_at=now,
                                            )
                                        )
                                    self.last_seen[employee_id] = now
                                else:
                                    label = f"Unknown ({similarity:.2f})"
                            elif probability is not None:
                                label = f"Low confidence ({probability:.2f})"

                            self.cv2.rectangle(
                                frame, (left, top), (right, bottom), color, 2
                            )
                            self.cv2.putText(
                                frame,
                                label,
                                (left, max(20, top - 10)),
                                self.cv2.FONT_HERSHEY_SIMPLEX,
                                0.7,
                                color,
                                2,
                            )
                if boxes is None or probabilities is None or len(boxes) == 0:
                    self.cv2.putText(
                        frame,
                        "No face detected",
                        (10, 30),
                        self.cv2.FONT_HERSHEY_SIMPLEX,
                        0.7,
                        (0, 0, 255),
                        2,
                    )

                self.cv2.imshow("Employee Attendance", frame)
                should_quit = self.cv2.waitKey(1) & 0xFF == ord("q")
                yield from frame_events
                if should_quit:
                    break
        finally:
            capture.release()
            self.cv2.destroyAllWindows()


def create_identity_source() -> IdentitySource:
    mode = os.getenv("ATTENDANCE_SOURCE", "webcam").strip().lower()
    if mode == "webcam":
        return FaceNetWebcamSource(
            camera_index=int(os.getenv("ATTENDANCE_CAMERA_INDEX", "0")),
            similarity_threshold=float(os.getenv("FACE_MATCH_THRESHOLD", "0.75")),
            min_detection_confidence=float(
                os.getenv("FACE_DETECTION_CONFIDENCE", "0.9")
            ),
            rearm_seconds=float(os.getenv("FACE_REARM_SECONDS", "5")),
            device_name=os.getenv("FACENET_DEVICE", "auto").strip().lower(),
        )
    if mode != "biometric":
        raise ValueError("ATTENDANCE_SOURCE must be 'webcam' or 'biometric'")

    adapter_path = os.getenv("ATTENDANCE_BIOMETRIC_ADAPTER", "").strip()
    if not adapter_path or ":" not in adapter_path:
        raise ValueError(
            "Biometric mode requires ATTENDANCE_BIOMETRIC_ADAPTER=module:Class; "
            "the adapter must implement events() and yield IdentityEvent values."
        )

    module_name, class_name = adapter_path.split(":", maxsplit=1)
    if not module_name or not class_name:
        raise ValueError("Biometric adapter must use the format module:Class")
    try:
        adapter_class = getattr(importlib.import_module(module_name), class_name)
    except (ImportError, AttributeError) as error:
        raise ImportError(
            f"Cannot load biometric adapter '{adapter_path}'"
        ) from error
    if not callable(adapter_class):
        raise TypeError(f"Biometric adapter '{adapter_path}' is not constructible")
    source = adapter_class()
    if not callable(getattr(source, "events", None)):
        raise TypeError("Biometric adapter must implement events()")
    return source


def main() -> int:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(message)s",
    )
    attendance_file = Path(
        os.getenv("ATTENDANCE_FILE", str(DEFAULT_ATTENDANCE_FILE))
    ).expanduser()

    try:
        source = create_identity_source()
        store = JsonAttendanceStore(attendance_file)
        try:
            for event in source.events():
                result = store.record(event)
                if result.action is AttendanceAction.ALREADY_COMPLETE:
                    logger.info(
                        "%s already has check-in and check-out for today",
                        result.employee_name,
                    )
                else:
                    logger.info(
                        "%s %s at %s via %s",
                        result.employee_name,
                        result.action.value.replace("_", " "),
                        result.occurred_at,
                        event.source,
                    )
        finally:
            close = getattr(source, "close", None)
            if callable(close):
                close()
    except (
        ImportError,
        OSError,
        RuntimeError,
        TypeError,
        ValueError,
    ) as error:
        logger.error("%s", error)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
