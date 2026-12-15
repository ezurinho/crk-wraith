import base64

import cv2
import numpy as np
import pytest

from crkwraith.templates import TemplateStore


def png_bytes(w: int = 60, h: int = 40) -> bytes:
    img = np.full((h, w, 3), 90, dtype=np.uint8)
    img[10:20, 10:30] = 255
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def test_save_list_scale_delete(tmp_path):
    store = TemplateStore(tmp_path / "templates")
    info = store.save_png("Play", png_bytes())
    assert info.name == "play"
    assert (info.width, info.height) == (60, 40)

    assert [t.name for t in store.list()] == ["play"]
    half = store.scaled(0.5)["play"]
    assert half.shape[:2] == (20, 30)
    assert store.scaled(1.0)["play"].shape[:2] == (40, 60)

    assert store.delete("play") is True
    assert store.delete("play") is False
    assert store.list() == []


def test_save_data_url_roundtrip(tmp_path):
    store = TemplateStore(tmp_path / "templates")
    url = "data:image/png;base64," + base64.b64encode(png_bytes()).decode()
    info = store.save_data_url("confirm", url)
    assert info.name == "confirm"


def test_bad_payload_and_tiny_image_rejected(tmp_path):
    store = TemplateStore(tmp_path / "templates")
    with pytest.raises(ValueError):
        store.save_png("x", b"not a png")
    with pytest.raises(ValueError):
        store.save_data_url("y", "data:image/png;base64,!!!notbase64")
    with pytest.raises(ValueError, match="too small"):
        store.save_png("tiny", png_bytes(3, 3))


def test_external_file_edit_is_picked_up(tmp_path):
    folder = tmp_path / "templates"
    store = TemplateStore(folder)
    store.save_png("a", png_bytes())
    (folder / "b.png").write_bytes(png_bytes())
    assert {t.name for t in store.list()} == {"a", "b"}
