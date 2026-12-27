"""Local CPU inference. Only constructed in the disposable PDF worker."""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import sys
from pathlib import Path
from typing import Any

from .resources import limit_threads

LAYOUT = "PP-DocLayout-S"
DETECTION = "PP-OCRv6_small_det"
STRUCTURE = "SLANet_plus"
_CLASSES = {
    LAYOUT: "LayoutDetection",
    DETECTION: "TextDetection",
    STRUCTURE: "TableStructureRecognition",
}


def _offline(event: str, args: tuple[Any, ...]) -> None:
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
        raise PermissionError("OFFLINE_OCR")


def validate_weights(root: Path, name: str) -> Path:
    manifest = json.loads(Path(__file__).with_name("models.json").read_text("utf-8"))
    folder = root / "models" / name
    for filename, digest in manifest[name]["files"].items():
        with (folder / filename).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
                raise ValueError("OCR_MODEL_INVALID")
    return folder


class Models:
    def __init__(self, scratch: Path):
        configured = os.getenv("EVIDENCE_SCAN_OCR_ROOT")
        self.root = (
            Path(configured) if configured else Path(__file__).resolve().parents[3] / "scan-ocr"
        )
        packages = self.root / "packages"
        if not self.root.is_absolute() or not (packages / "paddleocr").is_dir():
            raise ValueError("OCR_MODULE_UNAVAILABLE")
        sys.addaudithook(_offline)
        limit_threads()
        os.environ.update(
            PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True",
            PADDLE_PDX_CACHE_HOME=str(scratch / "paddlex"),
            PADDLE_HOME=str(scratch / "paddle"),
            HF_HUB_OFFLINE="1",
            FLAGS_use_mkldnn="0",
        )
        sys.dont_write_bytecode = True
        sys.path.insert(0, str(packages))
        self.cv = importlib.import_module("cv2")
        self.cv.setNumThreads(1)
        self.np = importlib.import_module("numpy")
        self._loaded: dict[str, Any] = {}

    def predict(self, name: str, gray: Any) -> Any:
        if name not in self._loaded:
            folder = validate_weights(self.root, name)
            model = getattr(importlib.import_module("paddleocr"), _CLASSES[name])
            self._loaded[name] = model(
                model_name=name,
                model_dir=str(folder),
                device="cpu",
                cpu_threads=1,
                enable_mkldnn=False,
                **({"threshold": 0.35} if name == LAYOUT else {}),
            )
        image = self.cv.cvtColor(gray, self.cv.COLOR_GRAY2BGR)
        return self._loaded[name].predict(image)[0]

    def decode(self, image: bytes) -> Any:
        return self.cv.imdecode(self.np.frombuffer(image, self.np.uint8), self.cv.IMREAD_GRAYSCALE)

    def encode(self, gray: Any) -> bytes:
        ok, png = self.cv.imencode(".png", gray)
        if not ok:
            raise ValueError("OCR_ENCODING_FAILED")
        return bytes(png)

    def lines(self, gray: Any) -> list[tuple[int, int, int, int]]:
        polygons = self.predict(DETECTION, gray)["dt_polys"]
        if len(polygons) > 1500:
            raise ValueError("TOO_MANY_LINES")
        boxes = []
        for polygon in polygons:
            x, y, w, h = self.cv.boundingRect(polygon.astype(self.np.int32))
            boxes.append((x, y, x + w, y + h))
        return boxes
