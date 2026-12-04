"""
MathOCR web server (FastAPI).

Run from the backend folder:
    uvicorn main:app --host 127.0.0.1 --port 8000

Then open http://127.0.0.1:8000 in your browser. The server also serves the
frontend, so no second program is needed.

API
    GET  /api/health      server and model status
    POST /api/recognize   form field "image" (+ optional "clean_up" = true/false)
"""
from __future__ import annotations

import base64
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import config
from image_processing import ImageValidationError, prepare_image, to_png_bytes
from model import ModelNotReadyError, engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("mathocr.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the model ONCE when the server starts (in the background).
    engine.start_loading_in_background()
    yield


app = FastAPI(title="MathOCR API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception):
    """Never send Python tracebacks to the browser; log them in the terminal instead."""
    log.exception("Unexpected error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong on the server. Please try again."})


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "model": engine.status(),
        "limits": {
            "max_upload_mb": config.MAX_UPLOAD_MB,
            "extensions": sorted(config.ALLOWED_EXTENSIONS),
        },
    }


async def read_upload(upload: UploadFile) -> bytes:
    """Read the upload but stop as soon as it is larger than the limit."""
    chunks, total = [], 0
    while chunk := await upload.read(1024 * 1024):
        total += len(chunk)
        if total > config.MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail=f"The image is larger than {config.MAX_UPLOAD_MB:g} MB.")
        chunks.append(chunk)
    return b"".join(chunks)


@app.post("/api/recognize")
async def recognize(image: UploadFile | None = File(None), clean_up: bool = Form(False)):
    if image is None or not image.filename:
        raise HTTPException(status_code=400, detail="Please choose an image to upload.")

    data = await read_upload(image)
    try:
        prepared = await run_in_threadpool(prepare_image, data, image.filename, clean_up)
    except ImageValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))

    try:
        result = await run_in_threadpool(engine.recognize, prepared.image)
    except ModelNotReadyError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception:
        log.exception("Recognition failed for %s", image.filename)
        raise HTTPException(status_code=500, detail="The model could not recognise this image. Please try another image.")

    if not result.latex:
        raise HTTPException(status_code=422, detail="No equation was recognised in this image. Try a clearer, closer image.")

    width, height = prepared.original_size
    processed_png = to_png_bytes(prepared.image)
    return {
        "latex": result.latex,
        "raw_output": result.raw_output,
        "seconds": round(result.seconds, 2),
        "device": engine.device,
        "image": {"width": width, "height": height, "filename": image.filename},
        "preprocessing": prepared.steps,
        "processed_image": "data:image/png;base64," + base64.b64encode(processed_png).decode("ascii"),
    }


# Serve the website (index.html, workspace.html, CSS, JS) from the same server.
# This is added last so the /api routes above take priority.
if config.FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=config.FRONTEND_DIR, html=True), name="frontend")
