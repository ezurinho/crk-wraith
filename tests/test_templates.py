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


def noise_png(w: int = 80, h: int = 50, seed: int = 7) -> bytes:
    rng = np.random.default_rng(seed)
    img = rng.integers(0, 256, (h, w, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def test_rename_preserves_png_bytes_and_updates_listing(tmp_path):
    store = TemplateStore(tmp_path / "templates")
    original = store.save_png("play", noise_png())
    before = store.png_path("play").read_bytes()

    info = store.rename("play", "tapped")
    assert info.name == "tapped"
    assert (info.width, info.height) == (80, 50)
    assert (info.width, info.height) == (original.width, original.height)
    assert store.png_path("tapped").read_bytes() == before
    assert not store.png_path("play").exists()
    assert [t.name for t in store.list()] == ["tapped"]


def test_rename_to_same_name_returns_info(tmp_path):
    store = TemplateStore(tmp_path / "templates")
    store.save_png("play", png_bytes())
    info = store.rename("play", "play")
    assert info.name == "play"
    assert store.png_path("play").is_file()


def test_rename_same_name_missing_template_raises(tmp_path):
    store = TemplateStore(tmp_path / "templates")
    with pytest.raises(ValueError, match="no template named ghost"):
        store.rename("ghost", "ghost")


def test_rename_missing_source_raises(tmp_path):
    store = TemplateStore(tmp_path / "templates")
    store.save_png("play", png_bytes())
    with pytest.raises(ValueError, match="no template named ghost"):
        store.rename("ghost", "tapped")
    assert [t.name for t in store.list()] == ["play"]


def test_rename_onto_existing_target_raises_and_keeps_both(tmp_path):
    store = TemplateStore(tmp_path / "templates")
    store.save_png("play", png_bytes(60, 40))
    store.save_png("confirm", png_bytes(64, 44))
    play_bytes = store.png_path("play").read_bytes()
    confirm_bytes = store.png_path("confirm").read_bytes()

    with pytest.raises(ValueError, match="template confirm already exists"):
        store.rename("play", "confirm")
    assert store.png_path("play").read_bytes() == play_bytes
    assert store.png_path("confirm").read_bytes() == confirm_bytes
    assert {t.name for t in store.list()} == {"play", "confirm"}


def test_rename_sanitizes_both_names(tmp_path):
    store = TemplateStore(tmp_path / "templates")
    store.save_png("Play!", png_bytes())
    info = store.rename("Play!", "Next Button!")
    assert info.name == "next-button"
    assert store.png_path("next-button").is_file()
    assert [t.name for t in store.list()] == ["next-button"]


def test_rename_keeps_noise_crop_readable(tmp_path):
    store = TemplateStore(tmp_path / "templates")
    src = noise_png(120, 60, seed=19)
    store.save_png("noise", src)
    before = store.current()["noise"].copy()
    info = store.rename("noise", "noise2")
    assert info.name == "noise2"
    loaded = store.current()["noise2"]
    assert loaded.shape == before.shape
    assert np.array_equal(loaded, before)


def test_reload_skips_a_png_deleted_between_glob_and_stat(tmp_path, monkeypatch):
    from pathlib import Path

    store = TemplateStore(tmp_path / "templates")
    store.save_png("keep", png_bytes())
    store.save_png("gone", png_bytes())
    real_stat = Path.stat

    def flaky_stat(self, *args, **kwargs):
        if self.name == "gone.png":
            raise FileNotFoundError(self)
        return real_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", flaky_stat)
    images = store.reload()
    assert "keep" in images and "gone" not in images
