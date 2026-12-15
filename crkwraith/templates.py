"""Template store: PNG crops on disk, OpenCV arrays in memory."""
from __future__ import annotations

import base64
import binascii
import os
import re
import threading
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .config import sanitize_name

DATA_URL_PREFIX = re.compile(r"^data:image/png;base64,", re.IGNORECASE)


@dataclass(frozen=True)
class TemplateInfo:
    name: str
    width: int
    height: int
    updated: float

    def to_json(self) -> dict:
        return {
            "name": self.name,
            "width": self.width,
            "height": self.height,
            "updated": self.updated,
        }


class TemplateStore:
    """Owns templates/*.png. Reads re-check the folder so edits made outside the app apply live."""

    def __init__(self, folder: Path) -> None:
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._images: dict[str, np.ndarray] = {}
        self._mtimes: dict[str, float] = {}
        self._scaled: dict[float, dict[str, np.ndarray]] = {}
        self.reload()

    # -- reads ---------------------------------------------------------
    def _scan(self) -> dict[str, float]:
        return {
            path.stem: path.stat().st_mtime
            for path in self.folder.glob("*.png")
            if path.is_file()
        }

    def reload(self) -> dict[str, np.ndarray]:
        with self._lock:
            images: dict[str, np.ndarray] = {}
            mtimes: dict[str, float] = {}
            for path in sorted(self.folder.glob("*.png")):
                image = cv2.imread(str(path), cv2.IMREAD_COLOR)
                if image is None or image.size == 0:
                    continue
                images[path.stem] = image
                mtimes[path.stem] = path.stat().st_mtime
            self._images = images
            self._mtimes = mtimes
            self._scaled.clear()
            return images

    def _refresh(self) -> None:
        if self._scan() != self._mtimes:
            self.reload()

    def current(self) -> dict[str, np.ndarray]:
        with self._lock:
            self._refresh()
            return dict(self._images)

    def scaled(self, scale: float) -> dict[str, np.ndarray]:
        """Templates resized for the running resolution, cached per scale."""
        key = round(float(scale), 4) or 1.0
        with self._lock:
            self._refresh()
            cached = self._scaled.get(key)
            if cached is None:
                cached = {}
                for name, image in self._images.items():
                    if abs(key - 1.0) < 1e-4:
                        cached[name] = image
                    else:
                        cached[name] = cv2.resize(
                            image, None, fx=key, fy=key, interpolation=cv2.INTER_AREA
                        )
                self._scaled = {key: cached}   # the engine runs one scale at a time
            return cached

    def list(self) -> list[TemplateInfo]:
        with self._lock:
            self._refresh()
            return [
                TemplateInfo(
                    name=name,
                    width=int(image.shape[1]),
                    height=int(image.shape[0]),
                    updated=self._mtimes.get(name, 0.0),
                )
                for name, image in sorted(self._images.items())
            ]

    def info(self, name: str) -> TemplateInfo | None:
        clean = sanitize_name(name)
        for info in self.list():
            if info.name == clean:
                return info
        return None

    def png_path(self, name: str) -> Path:
        return self.folder / f"{sanitize_name(name)}.png"

    # -- writes --------------------------------------------------------
    def save_png(self, name: str, png: bytes) -> TemplateInfo:
        clean = sanitize_name(name)
        image = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
        if image is None or image.size == 0:
            raise ValueError("payload is not a readable image")
        if min(image.shape[:2]) < 6:
            raise ValueError("template is too small (6 px minimum per side)")
        path = self.folder / f"{clean}.png"
        tmp = self.folder / f".{clean}.{os.getpid()}.tmp.png"
        if not cv2.imwrite(str(tmp), image):
            raise ValueError("could not encode PNG")
        os.replace(tmp, path)
        self.reload()
        info = self.info(clean)
        if info is None:
            raise ValueError("template vanished right after writing")
        return info

    def save_data_url(self, name: str, data_url: str) -> TemplateInfo:
        body = DATA_URL_PREFIX.sub("", str(data_url).strip())
        try:
            png = base64.b64decode(body, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ValueError("bad base64 payload") from exc
        return self.save_png(name, png)

    def delete(self, name: str) -> bool:
        path = self.png_path(name)
        if not path.is_file():
            return False
        path.unlink()
        self.reload()
        return True
