"""
Loads and runs the Hugging Face model ericmrib/math-ocr.

What the model is (from its model card and files on Hugging Face):
  * ericmrib/math-ocr is a LoRA adapter (PEFT), not a full model.
  * Its base model is Qwen/Qwen2.5-VL-3B-Instruct, a vision-language model.
  * It was fine-tuned on unsloth/LaTeX_OCR (about 76,000 image -> LaTeX pairs).
  * The documented way to load it is:
        base_model = AutoModelForImageTextToText.from_pretrained("Qwen/Qwen2.5-VL-3B-Instruct", device_map="auto")
        processor  = AutoProcessor.from_pretrained("Qwen/Qwen2.5-VL-3B-Instruct")
        model      = PeftModel.from_pretrained(base_model, "ericmrib/math-ocr")
  * The image-to-text pipeline does not work with Transformers v5, so the model is
    called directly with processor + model.generate(), which works in v4 and v5.

The engine is created once and loaded in a background thread when the server
starts, so the website opens immediately while the model (about 7.5 GB) downloads.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass

from PIL import Image

import config

log = logging.getLogger("mathocr.model")


class ModelNotReadyError(RuntimeError):
    """Recognition was requested before the model finished loading (or it failed)."""


@dataclass
class RecognitionResult:
    latex: str
    raw_output: str
    seconds: float


def clean_latex(text: str) -> str:
    """Remove wrappers the model sometimes adds around the LaTeX code."""
    text = text.strip()
    text = re.sub(r"^```(?:latex|tex)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    for left, right in (("$$", "$$"), ("\\[", "\\]"), ("\\(", "\\)"), ("$", "$")):
        if text.startswith(left) and text.endswith(right) and len(text) > len(left) + len(right):
            inner = text[len(left): -len(right)]
            if left == "$" and "$" in inner:
                break  # "$a$ and $b$" is not one wrapped formula
            text = inner
            break
    return text.strip()


class MathOCREngine:
    def __init__(self) -> None:
        self.state = "not_loaded"       # not_loaded | loading | ready | error | disabled
        self.message = "The model has not been loaded yet."
        self.device: str | None = None
        self.dtype: str | None = None
        self.load_seconds: float | None = None
        self._model = None
        self._processor = None
        self._lock = threading.Lock()   # one image at a time keeps memory use safe

    # ------------------------------------------------------------------ status
    def status(self) -> dict:
        return {
            "state": self.state,
            "message": self.message,
            "device": self.device,
            "dtype": self.dtype,
            "base_model": config.BASE_MODEL,
            "adapter": config.ADAPTER,
            "load_seconds": self.load_seconds,
        }

    # ------------------------------------------------------------------ loading
    def start_loading_in_background(self) -> None:
        if not config.LOAD_MODEL:
            self.state = "disabled"
            self.message = "Model loading is switched off (MATHOCR_LOAD_MODEL=0). Recognition is unavailable."
            return
        threading.Thread(target=self.load, name="model-loader", daemon=True).start()

    def _choose_device(self, torch) -> str:
        if config.DEVICE == "cuda" or (config.DEVICE == "auto" and torch.cuda.is_available()):
            if not torch.cuda.is_available():
                raise RuntimeError("MATHOCR_DEVICE is 'cuda' but no CUDA GPU is available.")
            return "cuda"
        return "cpu"

    def _check_cpu_memory(self) -> None:
        if config.FORCE_CPU:
            return
        try:
            import psutil

            total_gb = psutil.virtual_memory().total / 1024**3
        except Exception:
            return
        if total_gb < config.MIN_CPU_RAM_GB:
            raise MemoryError(
                f"This computer has {total_gb:.1f} GB of RAM and no CUDA GPU. The model needs about "
                f"{config.MIN_CPU_RAM_GB:g} GB to run on a CPU, so it was not loaded to avoid freezing the "
                "computer. Run the backend on Google Colab (GPU) instead; see README.md, section 5."
            )

    def load(self) -> None:
        self.state = "loading"
        self.message = "Loading the model. The first start downloads about 7.5 GB and can take several minutes."
        started = time.perf_counter()
        try:
            import torch
            from peft import PeftModel
            from transformers import AutoProcessor

            try:  # the class used in the model card
                from transformers import AutoModelForImageTextToText as ModelClass
            except ImportError:  # older Transformers versions
                from transformers import Qwen2_5_VLForConditionalGeneration as ModelClass

            device = self._choose_device(torch)
            if device == "cpu":
                self._check_cpu_memory()
            # float16 on a GPU (the model was fine-tuned in fp16 on a Tesla T4);
            # bfloat16 on a CPU halves memory compared with float32.
            dtype = torch.float16 if device == "cuda" else torch.bfloat16
            self.device, self.dtype = device, str(dtype).replace("torch.", "")

            log.info("Loading base model %s on %s (%s)", config.BASE_MODEL, device, self.dtype)
            import transformers
            from packaging.version import Version

            # Transformers 4.56+ calls the precision argument "dtype"; older versions "torch_dtype".
            dtype_arg = "dtype" if Version(transformers.__version__) >= Version("4.56") else "torch_dtype"
            base = ModelClass.from_pretrained(
                config.BASE_MODEL,
                device_map="auto" if device == "cuda" else None,
                low_cpu_mem_usage=True,
                **{dtype_arg: dtype},
            )

            log.info("Applying LoRA adapter %s", config.ADAPTER)
            model = PeftModel.from_pretrained(base, config.ADAPTER)
            model = model.merge_and_unload()  # one merged model runs faster
            model.eval()

            processor = AutoProcessor.from_pretrained(config.BASE_MODEL)
            self._model, self._processor = model, processor
            self.load_seconds = round(time.perf_counter() - started, 1)
            self.state = "ready"
            self.message = f"Model ready on {device.upper()} (loaded in {self.load_seconds} s)."
            log.info(self.message)
        except MemoryError as exc:
            self.state, self.message = "error", str(exc)
            log.error(self.message)
        except ImportError as exc:
            self.state = "error"
            self.message = f"A required library is missing ({exc.name}). Run: pip install -r requirements.txt"
            log.exception("Model libraries missing")
        except Exception as exc:  # network problems, disk full, version mismatch, ...
            self.state = "error"
            self.message = f"The model could not be loaded: {type(exc).__name__}. See the backend terminal for details."
            log.exception("Model loading failed")

    # ------------------------------------------------------------------ inference
    def _build_messages(self, prompt: str, position: str) -> list[dict]:
        content: list[dict] = [{"type": "image"}]
        if prompt:
            text = {"type": "text", "text": prompt}
            content = [text, {"type": "image"}] if position == "before" else [{"type": "image"}, text]
        return [{"role": "user", "content": content}]

    def recognize(self, image: Image.Image, prompt: str | None = None, position: str | None = None) -> RecognitionResult:
        if self.state != "ready":
            raise ModelNotReadyError(self.message)
        import torch

        prompt = config.PROMPT if prompt is None else prompt
        position = position or config.PROMPT_POSITION
        messages = self._build_messages(prompt, position)

        model, processor = self._model, self._processor
        if model is None or processor is None:
            raise ModelNotReadyError(self.message)

        with self._lock:
            started = time.perf_counter()
            text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            inputs = processor(text=[text], images=[image], return_tensors="pt").to(model.device)
            with torch.inference_mode():
                output_ids = model.generate(
                    **inputs, max_new_tokens=config.MAX_NEW_TOKENS, do_sample=False
                )
            new_tokens = output_ids[:, inputs["input_ids"].shape[1]:]
            raw = processor.batch_decode(new_tokens, skip_special_tokens=True)[0]
            seconds = time.perf_counter() - started

        return RecognitionResult(latex=clean_latex(raw), raw_output=raw, seconds=seconds)


# The single shared engine used by the web server
engine = MathOCREngine()
