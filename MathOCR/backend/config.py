"""
MathOCR settings.

Every value can be changed with an environment variable, for example in
PowerShell:   $env:MATHOCR_DEVICE = "cpu"
or in Command Prompt:   set MATHOCR_DEVICE=cpu
"""
import os
from pathlib import Path


def _env(name: str, default: str) -> str:
    return os.getenv(name, default).strip()


def _flag(name: str, default: str) -> bool:
    return _env(name, default).lower() in {"1", "true", "yes", "on"}


# --- Model ---------------------------------------------------------------
# ericmrib/math-ocr is a LoRA adapter. Its adapter_config.json points to this base model.
BASE_MODEL = _env("MATHOCR_BASE_MODEL", "Qwen/Qwen2.5-VL-3B-Instruct")
ADAPTER = _env("MATHOCR_ADAPTER", "ericmrib/math-ocr")

# The model card does not document a prompt. This is the instruction used with the
# unsloth/LaTeX_OCR training dataset. Use backend/prompt_check.py to compare prompts.
PROMPT = _env("MATHOCR_PROMPT", "Write the LaTeX representation for this image.")
# "before" = instruction text first, then the image (the order used in the
# unsloth/LaTeX_OCR fine-tuning recipe); "after" = image first.
PROMPT_POSITION = _env("MATHOCR_PROMPT_POSITION", "before").lower()

MAX_NEW_TOKENS = int(_env("MATHOCR_MAX_NEW_TOKENS", "512"))

# "auto" uses a CUDA GPU when available, otherwise the CPU.
DEVICE = _env("MATHOCR_DEVICE", "auto").lower()

# The base model needs about 7.5 GB of memory in 16-bit precision. On a CPU-only
# computer with less RAM than this, loading would freeze the computer, so the
# backend refuses and explains why. Set MATHOCR_FORCE_CPU=1 to try anyway.
MIN_CPU_RAM_GB = float(_env("MATHOCR_MIN_CPU_RAM_GB", "14"))
FORCE_CPU = _flag("MATHOCR_FORCE_CPU", "0")

# Set to 0 to start the server without loading the model (to work on the design).
# Recognition then returns a clear "model not loaded" error. No fake results.
LOAD_MODEL = _flag("MATHOCR_LOAD_MODEL", "1")

# --- Uploads ---------------------------------------------------------------
MAX_UPLOAD_MB = float(_env("MATHOCR_MAX_UPLOAD_MB", "10"))
MAX_UPLOAD_BYTES = int(MAX_UPLOAD_MB * 1024 * 1024)
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP", "BMP", "GIF", "TIFF", "MPO"}
MIN_IMAGE_SIDE = 16             # pixels
MAX_IMAGE_PIXELS = 40_000_000   # protects against "decompression bomb" images

# Size sent to the model. The training images are small, tightly cropped
# equations, so very large photos are reduced to save memory and time.
MODEL_MAX_SIDE = int(_env("MATHOCR_MODEL_MAX_SIDE", "1280"))
MODEL_MAX_PIXELS = int(_env("MATHOCR_MODEL_MAX_PIXELS", str(1024 * 1024)))
MODEL_MIN_HEIGHT = 48

# --- Web -------------------------------------------------------------------
CORS_ORIGINS = [o.strip() for o in _env("MATHOCR_CORS_ORIGINS", "*").split(",") if o.strip()]
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
