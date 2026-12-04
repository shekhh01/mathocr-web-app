"""Tests for image validation and preprocessing (no model needed)."""
import io

import numpy as np
import pytest
from PIL import Image, ImageDraw

import config
from image_processing import ImageValidationError, load_image, prepare_image
from model import clean_latex
from tests.conftest import png_bytes


def test_valid_png_is_accepted(equation_png):
    prepared = prepare_image(equation_png, "equation.png")
    assert prepared.image.mode == "RGB"
    assert prepared.original_size == (420, 120)


def test_jpeg_is_accepted(equation_png):
    buffer = io.BytesIO()
    Image.open(io.BytesIO(equation_png)).save(buffer, format="JPEG")
    assert prepare_image(buffer.getvalue(), "photo.jpg").image.mode == "RGB"


@pytest.mark.parametrize("name, data", [("notes.docx", b"PK\x03\x04 not an image"), ("script.exe", b"MZ")])
def test_unsupported_extension_is_rejected(name, data):
    with pytest.raises(ImageValidationError) as error:
        load_image(data, name)
    assert error.value.status_code == 415


def test_fake_image_is_rejected():
    with pytest.raises(ImageValidationError) as error:
        load_image(b"this is just text", "fake.png")
    assert error.value.status_code == 415


def test_empty_file_is_rejected():
    with pytest.raises(ImageValidationError):
        load_image(b"", "empty.png")


def test_too_large_file_is_rejected(monkeypatch, equation_png):
    monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 100)
    with pytest.raises(ImageValidationError) as error:
        load_image(equation_png, "big.png")
    assert error.value.status_code == 413


def test_blank_image_is_rejected():
    with pytest.raises(ImageValidationError):
        load_image(png_bytes(Image.new("RGB", (300, 100), "white")), "blank.png")


def test_tiny_image_is_rejected():
    with pytest.raises(ImageValidationError):
        load_image(png_bytes(Image.new("RGB", (8, 8), "black")), "tiny.png")


def test_transparent_png_gets_white_background():
    image = Image.new("RGBA", (300, 100), (0, 0, 0, 0))
    ImageDraw.Draw(image).text((20, 40), "a + b", fill=(0, 0, 0, 255))
    loaded = load_image(png_bytes(image), "transparent.png")
    assert loaded.mode == "RGB"
    assert loaded.getpixel((0, 0)) == (255, 255, 255)


def test_large_image_is_reduced():
    image = Image.new("RGB", (4000, 1000), "white")
    ImageDraw.Draw(image).rectangle((100, 400, 3900, 600), fill="black")
    prepared = prepare_image(png_bytes(image), "large.png")
    assert max(prepared.image.size) <= config.MODEL_MAX_SIDE
    assert prepared.original_size == (4000, 1000)


def test_small_image_is_enlarged():
    image = Image.new("RGB", (120, 20), "white")
    ImageDraw.Draw(image).line((5, 10, 115, 10), fill="black", width=2)
    prepared = prepare_image(png_bytes(image), "small.png")
    assert prepared.image.size[1] >= config.MODEL_MIN_HEIGHT


def test_photo_clean_up_crops_empty_paper():
    # grey "paper" with a shadow gradient and a small equation in the middle
    gray = np.full((800, 1200), 225, np.uint8)
    gray = (gray * np.linspace(1.0, 0.65, 1200)[None, :]).astype(np.uint8)
    image = Image.fromarray(gray).convert("RGB")
    draw = ImageDraw.Draw(image)
    for i in range(6):
        draw.rectangle((450 + i * 50, 380, 480 + i * 50, 420), fill=(30, 30, 30))
    prepared = prepare_image(png_bytes(image), "photo.png", clean_up=True)
    assert "Cropped empty space around the equation" in prepared.steps
    assert prepared.image.size[0] < 600


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("$$x^2$$", "x^2"),
        ("```latex\n\\frac{a}{b}\n```", "\\frac{a}{b}"),
        ("\\[ a + b \\]", "a + b"),
        ("$x$ + $y$", "$x$ + $y$"),
        ("  x^{2}  ", "x^{2}"),
    ],
)
def test_clean_latex(raw, expected):
    assert clean_latex(raw) == expected
