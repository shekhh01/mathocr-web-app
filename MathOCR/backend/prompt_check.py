"""
Accuracy and prompt check for the real ericmrib/math-ocr model.

The model card does not document which instruction (prompt) was used for
training, so this script measures it instead of guessing:

  1. It draws 8 calculus equations whose correct LaTeX is known
     (printed with matplotlib) and adds any images from --images.
  2. It runs every equation through the real model with several prompts.
  3. It prints how many each prompt gets right and recommends the best one.

Needs a GPU (Google Colab) or a computer with 16 GB+ RAM, and matplotlib:
    pip install matplotlib
    python prompt_check.py
    python prompt_check.py --images ../my_photos        # also show results for your photos

Set the winner with the MATHOCR_PROMPT / MATHOCR_PROMPT_POSITION settings
(see config.py) before starting the server.
"""
from __future__ import annotations

import argparse
import io
import re
import sys
from pathlib import Path

from PIL import Image

import config
from image_processing import prepare_image
from model import engine

TESTS = [
    r"\int_{0}^{1} x^{2} dx",
    r"\frac{d}{dx} \sin x = \cos x",
    r"\lim_{x \to 0} \frac{\sin x}{x} = 1",
    r"f(x) = 3x^{2} + 2x - 5",
    r"\sum_{n=1}^{\infty} \frac{1}{n^{2}}",
    r"\sqrt{x^{2} + y^{2}}",
    r"\frac{a + b}{c - d}",
    r"e^{i \pi} + 1 = 0",
]

CANDIDATES = [
    ("Write the LaTeX representation for this image.", "before"),
    ("Write the LaTeX representation for this image.", "after"),
    ("Convert the mathematical expression in this image to LaTeX. Output only the LaTeX code.", "after"),
    ("", "after"),  # image only
]


def render(latex: str) -> Image.Image:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure = plt.figure(figsize=(6, 1.3), dpi=150)
    figure.text(0.5, 0.5, f"${latex}$", fontsize=26, ha="center", va="center")
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png", facecolor="white")
    plt.close(figure)
    return Image.open(io.BytesIO(buffer.getvalue())).convert("RGB")


def normalise(latex: str) -> str:
    """Ignore differences that render the same (spaces, braces, \\left, \\,)."""
    latex = re.sub(r"\\(left|right|displaystyle|,|;|!|quad)", "", latex)
    latex = latex.replace("\\mathrm", "").replace("\\operatorname", "")
    return re.sub(r"[\s{}]", "", latex)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--images", type=Path, help="folder with your own equation images (optional)")
    args = parser.parse_args()

    print(f"Loading {config.ADAPTER} on {config.BASE_MODEL} ...")
    engine.load()
    if engine.state != "ready":
        print("Model not available:", engine.message)
        return 1
    print(engine.message)

    images = [(latex, prepare_image(_png(render(latex)), "test.png").image) for latex in TESTS]
    scores = {}
    for prompt, position in CANDIDATES:
        label = f"{prompt!r} (text {position} image)"
        print("\n" + "=" * 100 + f"\nPROMPT: {label}")
        correct = 0
        for expected, image in images:
            got = engine.recognize(image, prompt=prompt, position=position).latex
            ok = normalise(got) == normalise(expected)
            correct += ok
            print(f"  {'OK  ' if ok else 'DIFF'}  expected {expected!r:45} got {got!r}")
        scores[(prompt, position)] = correct
        print(f"  -> {correct}/{len(TESTS)} exactly right")

    best = max(scores, key=scores.get)
    print("\n" + "=" * 100)
    print(f"BEST: MATHOCR_PROMPT={best[0]!r}  MATHOCR_PROMPT_POSITION={best[1]}  ({scores[best]}/{len(TESTS)})")
    print("Note: DIFF does not always mean wrong. Different spacing or symbols can render the same; read the lines above.")

    if args.images:
        print("\nYour images (with the best prompt):")
        for path in sorted(args.images.iterdir()):
            if path.suffix.lower() in config.ALLOWED_EXTENSIONS:
                prepared = prepare_image(path.read_bytes(), path.name, clean_up=True)
                result = engine.recognize(prepared.image, prompt=best[0], position=best[1])
                print(f"  {path.name}: {result.latex}   ({result.seconds:.1f} s)")
    return 0


def _png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


if __name__ == "__main__":
    sys.exit(main())
