"""Template store: PNG crops on disk, OpenCV arrays in memory."""
from __future__ import annotations

import base64
import binascii
import os
import re
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from .config import sanitize_name

DATA_URL_PREFIX = re.compile(r"^data:image/png;base64,", re.IGNORECASE)
MAX_TEMPLATE_BYTES = 4 * 1024 * 1024   # a crop is a few KB; 4 MB is a guard, not a limit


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
        scanned: dict[str, float] = {}
        for path in self.folder.glob("*.png"):
            try:
                if path.is_file():
                    scanned[path.stem] = path.stat().st_mtime
            except OSError:
                continue           # deleted between glob and stat: just skip it this round
        return scanned

    def reload(self) -> dict[str, np.ndarray]:
        with self._lock:
            images: dict[str, np.ndarray] = {}
            mtimes: dict[str, float] = {}
            for path in sorted(self.folder.glob("*.png")):
                image = cv2.imread(str(path), cv2.IMREAD_COLOR)
                if image is None or image.size == 0:
                    continue
                try:
                    mtime = path.stat().st_mtime
                except OSError:
                    continue           # deleted between glob and stat: skip it this round
                images[path.stem] = image
                mtimes[path.stem] = mtime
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
                        continue
                    # explicit target size: cv2.resize(fx=...) throws when a side rounds to 0
                    height, width = image.shape[:2]
                    nw = max(1, round(width * key))
                    nh = max(1, round(height * key))
                    if nw < 2 or nh < 2:
                        continue           # scaled below a usable size at this resolution
                    cached[name] = cv2.resize(image, (nw, nh), interpolation=cv2.INTER_AREA)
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
        tmp = self.folder / f".{clean}.{uuid.uuid4().hex}.tmp.png"
        try:
            if not cv2.imwrite(str(tmp), image):
                raise ValueError("could not encode PNG")
            with self._lock:
                os.replace(tmp, path)
                self.reload()
        finally:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
        info = self.info(clean)
        if info is None:
            raise ValueError("template vanished right after writing")
        return info

    def save_data_url(self, name: str, data_url: str) -> TemplateInfo:
        body = DATA_URL_PREFIX.sub("", str(data_url).strip())
        if len(body) > MAX_TEMPLATE_BYTES * 2:      # base64 is ~4/3 the decoded size
            raise ValueError("template payload is larger than 4 MB")
        try:
            png = base64.b64decode(body, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ValueError("bad base64 payload") from exc
        if len(png) > MAX_TEMPLATE_BYTES:
            raise ValueError("template payload is larger than 4 MB")
        return self.save_png(name, png)

    def delete(self, name: str) -> bool:
        path = self.png_path(name)
        if not path.is_file():
            return False
        path.unlink()
        self.reload()
        return True

    def rename(self, old: str, new: str) -> TemplateInfo:
        """Rename the PNG on disk. Refuses to overwrite an existing template."""
        old_clean = sanitize_name(old)
        new_clean = sanitize_name(new)
        with self._lock:
            self._refresh()
            if old_clean == new_clean:
                info = self.info(old_clean)
                if info is None:
                    raise ValueError(f"no template named {old_clean}")
                return info
            src = self.folder / f"{old_clean}.png"
            dst = self.folder / f"{new_clean}.png"
            if not src.is_file():
                raise ValueError(f"no template named {old_clean}")
            if dst.exists():
                raise ValueError(f"template {new_clean} already exists")
            os.replace(src, dst)
            self.reload()
        info = self.info(new_clean)
        if info is None:
            raise ValueError("template vanished right after renaming")
        return info
