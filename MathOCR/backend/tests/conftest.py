"""Shared test setup. Run all tests from the backend folder with:  pytest -v"""
import io
import os
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

# Tests never download or load the real model
os.environ["MATHOCR_LOAD_MODEL"] = "0"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture
def equation_png() -> bytes:
    """A simple printed 'equation' on a white background."""
    image = Image.new("RGB", (420, 120), "white")
    draw = ImageDraw.Draw(image)
    draw.text((20, 40), "x^2 + 3x - 1 = 0", fill="black")
    draw.line((20, 90, 300, 90), fill="black", width=3)
    return png_bytes(image)
