# MathOCR – Mathematical Optical Character Recognition

MathOCR is a web application that recognises **handwritten and printed mathematical equations** in images and converts them into **editable LaTeX code**. You upload an image, the existing Hugging Face model [`ericmrib/math-ocr`](https://huggingface.co/ericmrib/math-ocr) reads it, and you get a rendered preview plus LaTeX you can edit, copy and download as a `.tex` file.

University capstone project · Python FastAPI backend · HTML/CSS/JavaScript frontend · KaTeX · Lucide icons

---

## 1. The AI model and what it needs

Facts taken from the model's Hugging Face page and files:

| Item | Value |
| --- | --- |
| Model | `ericmrib/math-ocr` |
| What it is | A **LoRA adapter** (PEFT), about 150 MB, not a complete model |
| Base model | `Qwen/Qwen2.5-VL-3B-Instruct` (vision-language model, about 7.5 GB download) |
| Training data | `unsloth/LaTeX_OCR` (about 76,000 image → LaTeX pairs), 4-bit QLoRA, 500 steps on one Tesla T4 |
| Task | Image → text (LaTeX) |
| Documented loading | `AutoModelForImageTextToText` + `AutoProcessor` for the base model, then `PeftModel.from_pretrained(base, "ericmrib/math-ocr")` |
| Hosted inference | None available, so the model must run on our own server |
| Prompt | **Not documented** on the model card |

How MathOCR uses it (`backend/model.py`):

1. Loads the base model and processor from `Qwen/Qwen2.5-VL-3B-Instruct`.
2. Attaches the `ericmrib/math-ocr` adapter with PEFT and merges it for faster inference.
3. Builds a chat message containing the image and the instruction, applies the chat template, and calls `model.generate()` with greedy decoding. The `image-to-text` pipeline is **not** used, because the model card says it no longer works in Transformers v5; the direct method works in v4.57+ and v5.
4. Removes `$…$`, `$$…$$` or code fences the model sometimes adds.

The model is loaded **once** when the server starts, in a background thread, so the website opens straight away and shows "Model loading…" until it is ready.

**About the prompt:** because the model card does not publish its training prompt, MathOCR uses the instruction from the `unsloth/LaTeX_OCR` fine-tuning recipe, *"Write the LaTeX representation for this image."*, with the text before the image. `backend/prompt_check.py` measures which prompt actually works best (section 8.3), and you can change it without touching code.

### GPU or CPU?

| Computer | Works? | Speed (rough) |
| --- | --- | --- |
| NVIDIA GPU with 8 GB+ memory (e.g. Google Colab T4) | ✅ recommended | a few seconds per equation |
| CPU only, **16 GB+ RAM** | ✅ works, slowly | roughly 30 seconds to several minutes per equation |
| CPU only, **8 GB RAM** (for example an Intel i5-1035G1 laptop) | ❌ not enough memory | – |

On a computer with less than 14 GB RAM and no GPU, the backend **refuses to load the model** instead of freezing the computer, and the website explains why. Use **Google Colab** (free GPU) in that case: section 5.

---

## 2. Project structure

```
MathOCR/
├── backend/
│   ├── main.py               FastAPI app: /api/health, /api/recognize, serves the website
│   ├── model.py              Loads ericmrib/math-ocr once and runs inference
│   ├── image_processing.py   Validation, resizing, optional photo clean-up
│   ├── config.py             All settings (environment variables)
│   ├── prompt_check.py       Measures accuracy of different prompts on the real model
│   ├── requirements.txt      Python dependencies
│   ├── README.md             Backend notes
│   └── tests/                pytest tests (image processing + API)
├── frontend/
│   ├── index.html            Landing page (hero, features, how it works, about)
│   ├── workspace.html        OCR workspace (upload, recognise, preview, editor, history)
│   ├── styles.css            All styling
│   ├── script.js             All frontend logic + API calls
│   └── assets/               favicon, illustration
├── colab/
│   └── MathOCR_Colab.ipynb   Runs the whole app with the real model on a free Colab GPU
├── .vscode/                  Recommended extensions, debug configuration
├── setup.bat                 One-time setup on Windows
├── run.bat                   Start the server on Windows
├── run_tests.bat             Run the automated tests on Windows
├── .gitignore
└── README.md
```

```
User → Website (HTML/CSS/JS) → POST /api/recognize → FastAPI
     → image_processing.py (validate, prepare) → model.py (ericmrib/math-ocr)
     → LaTeX → JSON response → KaTeX preview + editable code → copy / download .tex
```

---

## 3. Install the tools (once)

1. **Python 3.10, 3.11, 3.12 or 3.13** (Anaconda's Python works too) from https://www.python.org/downloads/ (tick **"Add python.exe to PATH"**)
2. **VS Code** from https://code.visualstudio.com/
3. Open the `MathOCR` folder in VS Code (**File → Open Folder**). Accept the recommended extensions (Python, Jupyter).

Internet access is needed the first time: Python packages (about 1 GB with PyTorch) and the model (about 7.5 GB).

---

## 4. Run on your own computer (needs a GPU or 16 GB+ RAM)

### Easy way (Windows)
Double-click **`run.bat`**. The first time, it runs `setup.bat` automatically (creates `backend\.venv` and installs everything); after that it starts straight away. The browser opens **http://127.0.0.1:8000**. Close the black window to stop the server.

`setup.bat` picks a Python that PyTorch supports (3.10–3.13: `py` launcher, Anaconda/Miniconda, python.org installs, then `python`), so a newer default Python (for example 3.15) does not break the installation. You can still run `setup.bat` on its own to reinstall.

### Manual way (VS Code terminal)
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```
Open **http://127.0.0.1:8000**. The backend serves the website too, so there is nothing else to start.

The first start downloads the model into the Hugging Face cache (`C:\Users\<you>\.cache\huggingface`). Watch the terminal: when you see `Model ready on …`, the status badge in the workspace turns green.

> **NVIDIA GPU on Windows?** Install the CUDA build of PyTorch first, from https://pytorch.org/get-started/locally/ (for example `pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121`), then `pip install -r requirements.txt`.

> **PowerShell says "running scripts is disabled"** when activating the venv: run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or use the Command Prompt terminal in VS Code.

---

## 5. Run with the real model on Google Colab (for laptops without a GPU)

1. Zip the `MathOCR` folder (right-click → **Send to → Compressed (zipped) folder**), or push it to GitHub.
2. Open https://colab.research.google.com → **File → Upload notebook** → `colab/MathOCR_Colab.ipynb`.
3. **Runtime → Change runtime type → T4 GPU → Save.**
4. Run the cells from top to bottom. Step 2 asks for your zip (or uses your GitHub address).
5. Step 6 prints an address like `https://something.trycloudflare.com`. **Open it**: the complete MathOCR website runs there with the real model.

Prefer the site from your own computer? Open `frontend/index.html` locally (or run the backend locally), go to the workspace, click the **⚙ Server settings** button and paste the Colab address. The status badge should show **Model ready · CUDA**.

The free Colab session stops after some idle time; run the notebook again and use the new address.

---

## 6. Using MathOCR

1. Open the site and click **Get Started** (or **Upload Image**).
2. Drag and drop an equation image, click **Browse files**, or paste a screenshot with **Ctrl + V**.
3. Check the preview (file name, dimensions, size). Use 🔄 to replace or 🗑 to remove the image.
4. For phone photos of paper, keep **Photo clean-up** on (it removes shadows and crops empty space). For screenshots and scans, leave it off.
5. Click **Recognize Equation** and wait (progress steps and a timer are shown).
6. Compare the **Mathematical Preview** with your image. Edit the **Generated LaTeX Code**; the preview updates as you type. An "Invalid LaTeX" message appears if the code cannot be rendered.
7. **Copy LaTeX** or **Download LaTeX (.tex)**. The `.tex` file is a complete document that compiles in Overleaf.
8. Your last 12 results are under **Recent Conversions** (saved in your browser only).

Tips for better accuracy: one equation per image, dark ink, good light, camera straight above the paper, and crop away other text.

---

## 7. API

| Method | Path | Body | Response |
| --- | --- | --- | --- |
| GET | `/api/health` | – | `{status, model: {state, message, device, …}, limits}` |
| POST | `/api/recognize` | multipart: `image` (file), `clean_up` (`true`/`false`, optional) | `{latex, raw_output, seconds, device, image: {width, height, filename}, preprocessing: [...], processed_image}` |

Error responses are `{"detail": "message"}` with: `400` bad or blank image · `413` larger than 10 MB · `415` unsupported type · `422` nothing recognised · `503` model loading or unavailable · `500` inference failed (internal details are only written to the server log).

Interactive API documentation: **http://127.0.0.1:8000/docs**

---

## 8. Testing

### 8.1 Automated tests (no model needed, about 1 second)
```bash
cd backend
.venv\Scripts\activate
pytest -v
```
Or double-click **`run_tests.bat`**. There are 18 image-processing tests (valid and invalid files, size limits, transparency, resizing, photo clean-up, LaTeX clean-up) and 8 API tests (health, website served, missing image, unsupported file, model unavailable → 503, response format, safe error messages, empty output). The API tests never load the real model.

### 8.2 Manual test plan

| # | Test | Steps | Expected result |
| --- | --- | --- | --- |
| 1 | Open the application | Start the server, open http://127.0.0.1:8000 | Landing page loads; **Get Started** opens the workspace; status badge shows the model state |
| 2 | Upload a valid image | Drag a PNG/JPG onto the drop zone | Preview with file name, dimensions and size; **Recognize Equation** becomes active |
| 3 | Upload an unsupported file | Choose a `.pdf` or `.docx` (select "All files" in the dialog) | Red error message and notification; nothing is sent |
| 4 | Handwritten equation | Photograph a handwritten equation, keep **Photo clean-up** on, recognise | LaTeX appears; open "Image sent to the model" to see the cleaned image |
| 5 | Printed equation | Screenshot an equation from a PDF or website, recognise | LaTeX close to the original |
| 6 | Generated LaTeX displayed | After 4/5 | Code shown in the editor with highlighting and line numbers |
| 7 | Preview rendered | After 4/5 | Rendered equation in the Mathematical Preview card |
| 8 | Edit the LaTeX | Change `x^{2}` to `x^{3}` | Preview updates immediately; **Edited** badge appears; **Original** restores |
| 9 | Copy the output | Click **Copy LaTeX**, paste into Notepad | Same code as in the editor (including your edits) |
| 10 | Download `.tex` | Click **Download LaTeX (.tex)** | A `.tex` file downloads; it compiles in Overleaf |
| 11 | Recognition failure | Stop the model (or `MATHOCR_LOAD_MODEL=0`) and recognise; or upload a blank image | Clear error message, no fake result |
| 12 | Invalid LaTeX | Type `\frac{1}{` | "Invalid LaTeX" warning with the reason |
| 13 | Mobile layout | Browser dev tools → phone size | Single column, hamburger menu works |

### 8.3 Accuracy and prompt check (real model, GPU)
```bash
cd backend
pip install matplotlib
python prompt_check.py                  # 8 known equations × 4 prompts
python prompt_check.py --images ..\my_photos
```
It prints how many equations each prompt gets exactly right and recommends settings for `MATHOCR_PROMPT` and `MATHOCR_PROMPT_POSITION`. Step 4 of the Colab notebook runs the same check.

**Honest note:** recognition is not perfect. Accuracy depends on image quality and handwriting, and the model card warns that complex or highly stylised formatting may produce inaccurate LaTeX. That is why MathOCR always shows an editable result and a preview to compare against.

---

## 9. Settings (environment variables)

| Variable | Default | Meaning |
| --- | --- | --- |
| `MATHOCR_PROMPT` | `Write the LaTeX representation for this image.` | Instruction sent with the image |
| `MATHOCR_PROMPT_POSITION` | `before` | Instruction `before` or `after` the image |
| `MATHOCR_DEVICE` | `auto` | `auto`, `cuda` or `cpu` |
| `MATHOCR_MIN_CPU_RAM_GB` | `14` | Minimum RAM to load the model on a CPU |
| `MATHOCR_FORCE_CPU` | `0` | `1` = try to load on CPU even with less RAM (may freeze the computer) |
| `MATHOCR_LOAD_MODEL` | `1` | `0` = start without the model (design work; recognition returns 503) |
| `MATHOCR_MAX_NEW_TOKENS` | `512` | Longest LaTeX the model may write |
| `MATHOCR_MAX_UPLOAD_MB` | `10` | Upload size limit |
| `MATHOCR_CORS_ORIGINS` | `*` | Websites allowed to call the API |

Example (Command Prompt): `set MATHOCR_PROMPT_POSITION=after` then `uvicorn main:app`.

---

## 10. Troubleshooting

| Problem | Solution |
| --- | --- |
| Badge says **Server offline** | The backend is not running, or Server settings points to the wrong address |
| **Model unavailable: … RAM …** | Not enough memory for CPU inference: use Colab (section 5) |
| **Model unavailable: … could not be loaded** | Read the backend terminal. Common causes: no internet, disk full, old library versions (`pip install -U -r requirements.txt`) |
| Stays on **Model loading…** | The first download is about 7.5 GB; wait and watch the terminal |
| Icons or the preview do not show | The page loads KaTeX, Lucide and the fonts from the internet; check your connection |
| Wrong LaTeX | Crop to one equation, use better light, try Photo clean-up on/off, edit the code |

---

## 11. Credits
- Model: [ericmrib/math-ocr](https://huggingface.co/ericmrib/math-ocr), a LoRA adapter on [Qwen/Qwen2.5-VL-3B-Instruct](https://huggingface.co/Qwen/Qwen2.5-VL-3B-Instruct)
- Libraries: FastAPI, Hugging Face Transformers and PEFT, PyTorch, Pillow, OpenCV, KaTeX, Lucide
