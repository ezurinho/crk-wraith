"""Raw `screencap` decoder: header layouts, size guards and the RGBA -> BGR swap."""
import struct

import numpy as np

from crkwraith.adb import MAX_DIM, decode_raw_screencap

# distinct RGBA pixels so a channel swap cannot hide
PIXELS = bytes([
    10, 20, 30, 255,      # r=10 g=20 b=30 a=255
    200, 150, 100, 128,   # r=200 g=150 b=100 a=128
    0, 0, 0, 0,
    255, 255, 255, 255,
])


def raw(width: int, height: int, pixels: bytes, colorspace: bytes = b"") -> bytes:
    return struct.pack("<III", width, height, 1) + colorspace + pixels


def test_12_byte_header_decodes_rgba_to_bgr():
    image = decode_raw_screencap(raw(2, 2, PIXELS))
    assert image is not None
    assert image.shape == (2, 2, 3)
    assert image.dtype == np.uint8
    # BGR order: the template handed to OpenCV is blue-first
    assert list(image[0, 0]) == [30, 20, 10]
    assert list(image[0, 1]) == [100, 150, 200]
    assert list(image[1, 0]) == [0, 0, 0]
    assert list(image[1, 1]) == [255, 255, 255]


def test_16_byte_header_with_colorspace_decodes_the_same():
    plain = decode_raw_screencap(raw(2, 2, PIXELS))
    with_cs = decode_raw_screencap(raw(2, 2, PIXELS, colorspace=b"\x00\x00\x00\x00"))
    assert with_cs is not None
    assert with_cs.shape == plain.shape
    assert np.array_equal(with_cs, plain)


def test_full_device_resolution_buffer_decodes():
    width, height = 1280, 720
    pixels = bytes([7, 8, 9, 255]) * (width * height)
    image = decode_raw_screencap(raw(width, height, pixels))
    assert image is not None
    assert image.shape == (height, width, 3)
    assert list(image[0, 0]) == [9, 8, 7]
    assert list(image[height - 1, width - 1]) == [9, 8, 7]


def test_truncated_and_overlong_payloads_return_none():
    assert decode_raw_screencap(raw(2, 2, PIXELS[:-1])) is None
    assert decode_raw_screencap(raw(2, 2, PIXELS + b"\x00")) is None
    # 20-byte header (8 bytes before pixels) is neither 12 nor 16
    assert decode_raw_screencap(raw(2, 2, PIXELS, colorspace=b"\x00" * 8)) is None


def test_short_buffer_returns_none():
    assert decode_raw_screencap(b"") is None
    assert decode_raw_screencap(b"\x00" * 11) is None


def test_zero_and_oversized_dimensions_return_none():
    assert decode_raw_screencap(struct.pack("<III", 0, 2, 1) + b"\x00" * 32) is None
    assert decode_raw_screencap(struct.pack("<III", 2, 0, 1) + b"\x00" * 32) is None
    assert decode_raw_screencap(struct.pack("<III", MAX_DIM + 1, 1, 1) + b"\x00" * 16) is None
    assert decode_raw_screencap(struct.pack("<III", 1, MAX_DIM + 1, 1) + b"\x00" * 16) is None
