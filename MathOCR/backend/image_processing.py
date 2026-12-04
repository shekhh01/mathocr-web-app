"""
Image validation and preprocessing for MathOCR.

The model (Qwen2.5-VL + ericmrib/math-ocr) takes an RGB image. Its own processor
already resizes and normalises pixels, so preprocessing is kept gentle:

Always (safe for every image):
  1. Check the file really is a supported image and is not too large.
  2. Rotate phone photos the right way up (EXIF orientation).
  3. Put transparent images on a white background and convert to RGB.
  4. Resize very large or very small images to a size the model handles well.

Optional "photo clean-up" (for phone photos of handwriting on paper):
  5. Flatten shadows and uneven lighting.
  6. Light noise removal.
  7. Crop away empty paper around the equation.

Nothing here binarises, thins or sharpens strokes, because that can break thin
symbols such as minus signs, fraction bars and dots.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

import config

Image.MAX_IMAGE_PIXELS = config.MAX_IMAGE_PIXELS


class ImageValidationError(ValueError):
    """The upload is not a usable image. The message is safe to show to users."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code  # 400 bad image, 413 too large, 415 wrong type


@dataclass
class PreparedImage:
    image: Image.Image                 # RGB image that goes to the model
    original_size: tuple[int, int]     # (width, height) of the upload
    steps: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def load_image(data: bytes, filename: str = "") -> Image.Image:
    """Validate the uploaded bytes and return an upright RGB Pillow image."""
    if not data:
        raise ImageValidationError("The uploaded file is empty.")
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise ImageValidationError(f"The image is larger than {config.MAX_UPLOAD_MB:g} MB.", 413)

    extension = Path(filename).suffix.lower()
    if filename and extension not in config.ALLOWED_EXTENSIONS:
        raise ImageValidationError(
            "Unsupported file type. Please upload a PNG, JPG, JPEG, WEBP, BMP, GIF or TIFF image.", 415
        )

    try:
        with Image.open(io.BytesIO(data)) as probe:
            image_format = probe.format
            probe.verify()  # detects truncated or corrupt files
        image = Image.open(io.BytesIO(data))
        image.load()
    except Image.DecompressionBombError:
        raise ImageValidationError("The image has too many pixels to process safely.")
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise ImageValidationError("This file is not a valid image or it is damaged.", 415)

    if image_format not in config.ALLOWED_FORMATS:
        raise ImageValidationError(f"Images in {image_format} format are not supported.", 415)

    image = ImageOps.exif_transpose(image)  # phone photos are often stored sideways

    if image.mode in ("RGBA", "LA", "P", "PA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        image = Image.alpha_composite(background, rgba)
    image = image.convert("RGB")

    width, height = image.size
    if min(width, height) < config.MIN_IMAGE_SIDE:
        raise ImageValidationError(f"The image is too small ({width} x {height} px).")
    if _is_blank(image):
        raise ImageValidationError("The image looks blank. Please upload an image that contains an equation.")
    return image


def _is_blank(image: Image.Image) -> bool:
    gray = np.asarray(image.convert("L").resize((128, 128)))
    return float(gray.std()) < 2.0


# ---------------------------------------------------------------------------
# Resizing (always applied)
# ---------------------------------------------------------------------------
def fit_for_model(image: Image.Image, steps: list[str]) -> Image.Image:
    width, height = image.size
    scale = min(1.0, config.MODEL_MAX_SIDE / max(width, height),
                (config.MODEL_MAX_PIXELS / (width * height)) ** 0.5)
    if scale < 1.0:
        new_size = (max(1, round(width * scale)), max(1, round(height * scale)))
        image = image.resize(new_size, Image.Resampling.LANCZOS)
        steps.append(f"Resized from {width} x {height} to {new_size[0]} x {new_size[1]} px")
    elif height < config.MODEL_MIN_HEIGHT:
        factor = config.MODEL_MIN_HEIGHT / height
        new_size = (round(width * factor), config.MODEL_MIN_HEIGHT)
        image = image.resize(new_size, Image.Resampling.LANCZOS)
        steps.append(f"Enlarged small image to {new_size[0]} x {new_size[1]} px")
    return image


# ---------------------------------------------------------------------------
# Optional photo clean-up
# ---------------------------------------------------------------------------
def _remove_shadows(gray: np.ndarray) -> np.ndarray:
    """Divide out the paper background so shadows and gradients disappear."""
    # The background is estimated on a 4x smaller copy with a wide kernel, so even thick
    # marker strokes (up to about 1/15 of the image) are treated as ink, not as shadow.
    h, w = gray.shape
    small = cv2.resize(gray, (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_AREA)
    size = max(9, (min(small.shape) // 15) | 1)  # odd kernel size
    small_bg = cv2.medianBlur(cv2.dilate(small, np.ones((size, size), np.uint8)), 9)
    background = cv2.resize(small_bg, (w, h), interpolation=cv2.INTER_LINEAR)
    background = np.maximum(background, gray)  # ink can never be brighter than its paper
    flat = cv2.divide(gray, background, scale=255)
    return cv2.normalize(flat, None, 0, 255, cv2.NORM_MINMAX)


def _ink_mask(gray: np.ndarray) -> np.ndarray:
    _, mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))


def _content_box(mask: np.ndarray):
    """Bounding box of the equation, ignoring page edges and stray specks."""
    H, W = mask.shape
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    keep = np.zeros_like(mask)
    flat_lines = []
    for i in range(1, count):
        x, y, w, h, area = stats[i]
        touches_border = x <= 1 or y <= 1 or x + w >= W - 1 or y + h >= H - 1
        hollow_frame = w * h > 0.15 * W * H and area < 0.05 * w * h
        if area < 4 or touches_border or hollow_frame:
            continue
        thin = False
        if max(w, h) > 40:
            # measure length and thickness along the shape's own angle, so tilted page edges count too
            points = cv2.findNonZero((labels[y:y + h, x:x + w] == i).astype(np.uint8))
            (_, _), (rw, rh), angle = cv2.minAreaRect(points)
            thin = max(rw, rh) >= 12 * max(1.0, min(rw, rh))
        if thin:
            if w > h and h < 0.1 * H:
                flat_lines.append(i)  # page edge OR a long fraction bar: decided below
            continue
        keep[labels == i] = 255
    if not cv2.countNonZero(keep):
        return None

    # Group nearby symbols and keep only groups with real ink.
    kernel = np.ones((max(15, H // 25), max(15, W // 25)), np.uint8)
    n, blob_labels = cv2.connectedComponents(cv2.dilate(keep, kernel))
    ink = [0] + [cv2.countNonZero(keep[blob_labels == b]) for b in range(1, n)]
    chosen = [b for b in range(1, n) if ink[b] >= 0.1 * max(ink)]
    keep = np.where(np.isin(blob_labels, chosen), keep, 0).astype(np.uint8)

    x, y, w, h = cv2.boundingRect(cv2.findNonZero(keep))
    for i in flat_lines:  # a flat line crossing the symbols is a fraction bar
        lx, ly, lw, lh, _ = stats[i]
        if y < ly + lh / 2 < y + h and lx < x + w and lx + lw > x:
            x0, y0 = min(x, lx), min(y, ly)
            x, y, w, h = x0, y0, max(x + w, lx + lw) - x0, max(y + h, ly + lh) - y0
    return x, y, w, h


def _paper_mask(gray: np.ndarray) -> np.ndarray | None:
    """Find the sheet of paper (the largest bright area) so a desk or table around it is ignored."""
    blurred = cv2.GaussianBlur(gray, (0, 0), 5)
    threshold, bright = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    darker = blurred[blurred <= threshold]
    if darker.size == 0 or float(darker.mean()) > 110:
        return None  # no clearly dark surface around the page (just a shadow or gradient)
    bright = cv2.morphologyEx(bright, cv2.MORPH_CLOSE, np.ones((25, 25), np.uint8))  # fill in the writing
    count, labels, stats, _ = cv2.connectedComponentsWithStats(bright)
    if count < 2:
        return None
    largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    area = stats[largest, cv2.CC_STAT_AREA]
    if not 0.2 * gray.size < area < 0.97 * gray.size:  # no clear sheet of paper
        return None
    paper = (labels == largest).astype(np.uint8) * 255
    return cv2.erode(paper, np.ones((15, 15), np.uint8))  # stay away from the paper's edge


def clean_photo(image: Image.Image, steps: list[str]) -> Image.Image:
    rgb = np.asarray(image)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)

    h, w = gray.shape
    centre = gray[h // 4: 3 * h // 4, w // 4: 3 * w // 4]
    threshold, _ = cv2.threshold(centre, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    if float(np.mean(centre < threshold)) > 0.6:  # light writing on a dark board
        gray = 255 - gray
        steps.append("Inverted light-on-dark image")
    paper = _paper_mask(gray)

    gray = _remove_shadows(gray)
    steps.append("Removed shadows and uneven lighting")

    gray = cv2.fastNlMeansDenoising(gray, None, h=10, templateWindowSize=7, searchWindowSize=21)
    steps.append("Reduced noise")

    ink = _ink_mask(gray)
    if paper is not None and paper.shape == ink.shape:
        ink = cv2.bitwise_and(ink, paper)
    box = _content_box(ink)
    if box:
        x, y, bw, bh = box
        pad = max(12, int(0.08 * max(bw, bh)))
        x0, y0, x1, y1 = max(0, x - pad), max(0, y - pad), min(w, x + bw + pad), min(h, y + bh + pad)
        if (x1 - x0) * (y1 - y0) < 0.9 * w * h:
            gray = gray[y0:y1, x0:x1]
            steps.append("Cropped empty space around the equation")

    return Image.fromarray(cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB))


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------
def prepare_image(data: bytes, filename: str = "", clean_up: bool = False) -> PreparedImage:
    image = load_image(data, filename)
    prepared = PreparedImage(image=image, original_size=image.size, steps=["Validated image", "Converted to RGB"])
    if clean_up:
        prepared.image = clean_photo(prepared.image, prepared.steps)
    prepared.image = fit_for_model(prepared.image, prepared.steps)
    return prepared


def to_png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
