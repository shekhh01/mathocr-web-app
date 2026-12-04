# MathOCR backend

FastAPI server that validates uploaded images, runs the Hugging Face model
`ericmrib/math-ocr` (LoRA adapter on `Qwen/Qwen2.5-VL-3B-Instruct`) and returns LaTeX.
It also serves the website from `../frontend`.

## Files
| File | Purpose |
| --- | --- |
| `main.py` | FastAPI app, routes `/api/health` and `/api/recognize`, safe error handling, static website |
| `model.py` | `MathOCREngine`: loads the model once (background thread), runs `generate()`, cleans the output |
| `image_processing.py` | Validates uploads (type, size, corrupt, blank), EXIF rotation, RGB, resizing, optional photo clean-up |
| `config.py` | Settings read from environment variables |
| `prompt_check.py` | Compares prompts on 8 known equations with the real model |
| `tests/` | pytest tests (the real model is never loaded) |

## Run
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```
Open http://127.0.0.1:8000 (website) or http://127.0.0.1:8000/docs (API documentation).

## Test
```bash
pytest -v
```

## Memory
The base model needs about 7.5 GB in 16-bit precision. Without a CUDA GPU and with less than
`MATHOCR_MIN_CPU_RAM_GB` (default 14) of RAM, the model is not loaded and `/api/health` explains
why. Use the Colab notebook in `../colab` in that case.
