/* ==========================================================================
   MathOCR – Frontend logic
   Used by both pages:
     index.html      (data-page="landing")    navigation, animations, demo
     workspace.html  (data-page="workspace")  upload, recognition, editor, history
   ========================================================================== */
(() => {
  "use strict";

  // ------------------------------------------------------------------------
  // Shared helpers
  // ------------------------------------------------------------------------
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const page = document.body.dataset.page;

  const API_STORAGE_KEY = "mathocr_api_base";
  const HISTORY_KEY = "mathocr_history_v1";
  const ALLOWED_EXTENSIONS = ["png", "jpg", "jpeg", "webp", "bmp", "gif", "tif", "tiff"];
  let maxUploadMB = 10;

  /** Address of the FastAPI backend. Same server by default; can be changed in Settings. */
  const DEFAULT_BACKEND = "http://127.0.0.1:8000";
  // Ports used by front-end preview tools (VS Code Live Server, Vite, etc.). When the page is
  // opened through one of these, the FastAPI backend is NOT on the same address.
  const PREVIEW_PORTS = ["5500", "5501", "5502", "5173", "3000", "4200", "8080"];
  let detectedBase = null; // backend address found automatically (see findBackend)

  /** Address of the FastAPI backend: Settings value > detected address > best guess. */
  function apiBase() {
    const saved = (localStorage.getItem(API_STORAGE_KEY) || "").trim();
    if (saved) return saved.replace(/\/+$/, "");
    if (detectedBase) return detectedBase;
    const servedOverHttp = location.protocol === "http:" || location.protocol === "https:";
    if (servedOverHttp && !PREVIEW_PORTS.includes(location.port)) return location.origin;
    return DEFAULT_BACKEND; // opened from Live Server or directly from the file system
  }

  /** Try the usual backend addresses and remember the first one that answers like MathOCR. */
  async function findBackend() {
    const candidates = [location.origin, DEFAULT_BACKEND, "http://localhost:8000"]
      .filter((url, i, all) => url && url.startsWith("http") && all.indexOf(url) === i);
    for (const base of candidates) {
      try {
        const response = await fetch(`${base}/api/health`, { cache: "no-store" });
        const data = await response.json();
        if (response.ok && data && data.status === "ok" && data.model) {
          detectedBase = base;
          return true;
        }
      } catch {
        /* try the next address */
      }
    }
    return false;
  }

  function refreshIcons() {
    if (window.lucide && typeof window.lucide.createIcons === "function") window.lucide.createIcons();
  }

  function escapeHtml(text) {
    return text.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  }

  function formatBytes(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / 1024 / 1024).toFixed(2)} MB`;
  }

  /** Render LaTeX with KaTeX. Returns null on success or the error message. */
  function renderMath(latex, element, { display = true } = {}) {
    if (!window.katex) {
      element.textContent = latex;
      return "The KaTeX library could not be loaded (check your internet connection).";
    }
    try {
      window.katex.render(latex, element, { displayMode: display, throwOnError: true, strict: "ignore", trust: false });
      return null;
    } catch (error) {
      element.textContent = "";
      return String(error.message || error).replace(/^KaTeX parse error:\s*/, "");
    }
  }

  // ------------------------------------------------------------------------
  // Toast notifications
  // ------------------------------------------------------------------------
  const TOAST_ICONS = { success: "circle-check", error: "circle-x", info: "info" };

  function toast(title, message = "", type = "success", time = 4000) {
    const container = $("#toasts");
    if (!container) return;
    const element = document.createElement("div");
    element.className = `toast toast-${type}`;
    element.style.setProperty("--toast-time", `${time}ms`);
    element.innerHTML = `
      <span class="toast-icon"><i data-lucide="${TOAST_ICONS[type] || "info"}"></i></span>
      <span class="toast-body"><strong>${escapeHtml(title)}</strong>${message ? `<span>${escapeHtml(message)}</span>` : ""}</span>`;
    container.appendChild(element);
    refreshIcons();
    setTimeout(() => {
      element.classList.add("leaving");
      element.addEventListener("animationend", () => element.remove(), { once: true });
    }, time);
  }

  // ------------------------------------------------------------------------
  // Navigation (both pages)
  // ------------------------------------------------------------------------
  function setupNavigation() {
    const navbar = $("#navbar");
    const toggle = $("#navToggle");
    const links = $("#navLinks");

    const onScroll = () => navbar && navbar.classList.toggle("scrolled", window.scrollY > 10);
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();

    if (toggle && links) {
      toggle.addEventListener("click", () => {
        const open = links.classList.toggle("open");
        toggle.setAttribute("aria-expanded", String(open));
      });
      links.addEventListener("click", (event) => {
        if (event.target.closest("a, button")) {
          links.classList.remove("open");
          toggle.setAttribute("aria-expanded", "false");
        }
      });
      document.addEventListener("click", (event) => {
        if (!links.contains(event.target) && !toggle.contains(event.target)) links.classList.remove("open");
      });
    }

    const year = $("#year");
    if (year) year.textContent = new Date().getFullYear();
  }

  function setupReveal() {
    const items = $$(".reveal");
    if (!("IntersectionObserver" in window)) {
      items.forEach((item) => item.classList.add("visible"));
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("visible");
          observer.unobserve(entry.target);
        }
      }),
      { threshold: 0.12 }
    );
    items.forEach((item, index) => {
      item.style.transitionDelay = `${(index % 4) * 70}ms`;
      observer.observe(item);
    });
  }

  // ========================================================================
  // LANDING PAGE
  // ========================================================================
  function initLanding() {
    // Highlight the menu item of the section on screen
    const navLinks = $$(".nav-link[data-section]");
    const sections = navLinks.map((link) => document.getElementById(link.dataset.section)).filter(Boolean);
    const updateActive = () => {
      const y = window.scrollY + window.innerHeight * 0.35;
      let current = sections[0];
      sections.forEach((section) => { if (section.offsetTop <= y) current = section; });
      navLinks.forEach((link) => link.classList.toggle("active", link.dataset.section === current.id));
    };
    window.addEventListener("scroll", updateActive, { passive: true });
    updateActive();

    // Typewriter effect for the image-to-LaTeX illustration
    const preview = $("#demoPreview");
    const code = $("#demoCode");
    if (!preview || !code) return;
    const latex = preview.dataset.latex;
    renderMath(latex, preview);
    let index = 0;
    const type = () => {
      code.textContent = latex.slice(0, index);
      index += 1;
      if (index <= latex.length) setTimeout(type, 45);
      else setTimeout(() => { index = 0; type(); }, 3500);
    };
    type();
  }

  // ========================================================================
  // WORKSPACE
  // ========================================================================
  function initWorkspace() {
    // ----- Elements -------------------------------------------------------
    const el = {
      dropzone: $("#dropzone"), fileInput: $("#fileInput"), browseBtn: $("#browseBtn"),
      previewBox: $("#previewBox"), previewImage: $("#previewImage"), scanOverlay: $("#scanOverlay"),
      fileName: $("#fileName"), fileDetails: $("#fileDetails"),
      replaceBtn: $("#replaceBtn"), removeBtn: $("#removeBtn"), cleanUp: $("#cleanUpToggle"),
      recognizeBtn: $("#recognizeBtn"), loadingText: $("#loadingText"),
      progressBox: $("#progressBox"), progressSteps: $$("#progressSteps li"), elapsed: $("#elapsed"),
      uploadError: $("#uploadError"), uploadErrorText: $("#uploadErrorText"), maxSize: $("#maxSize"),
      emptyState: $("#emptyState"), results: $("#results"),
      mathOutput: $("#mathOutput"), latexError: $("#latexError"), latexErrorText: $("#latexErrorText"),
      resultMeta: $("#resultMeta"), editedBadge: $("#editedBadge"),
      input: $("#latexInput"), highlight: $("#highlight"), gutter: $("#gutter"), charCount: $("#charCount"),
      processedPanel: $("#processedPanel"), processedImage: $("#processedImage"), stepChips: $("#stepChips"),
      historyGrid: $("#historyGrid"), historyEmpty: $("#historyEmpty"), clearHistoryBtn: $("#clearHistoryBtn"),
      modelStatus: $("#modelStatus"), modelBanner: $("#modelBanner"),
      modelBannerTitle: $("#modelBannerTitle"), modelBannerText: $("#modelBannerText"),
      settingsModal: $("#settingsModal"), apiUrlInput: $("#apiUrlInput"), connectionResult: $("#connectionResult"),
    };

    const state = {
      file: null,             // the selected File
      previewUrl: null,       // object URL for the preview <img>
      original: "",           // LaTeX returned by the model (for "Original" and the Edited badge)
      currentName: "equation",
      currentHistoryId: null,
      busy: false,
      modelState: "checking",
    };

    // ----------------------------------------------------------------------
    // Model / server status
    // ----------------------------------------------------------------------
    let healthTimer = null;

    function setStatus(kind, text, title) {
      el.modelStatus.className = `status-pill status-${kind}`;
      el.modelStatus.querySelector(".status-text").textContent = text;
      el.modelStatus.title = title || text;
    }

    function showBanner(title, text) {
      el.modelBannerTitle.textContent = title;
      el.modelBannerText.textContent = text;
      el.modelBanner.classList.remove("hidden");
    }

    async function checkHealth() {
      clearTimeout(healthTimer);
      let next = 60000;
      try {
        const response = await fetch(`${apiBase()}/api/health`, { cache: "no-store" });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const data = await response.json();
        state.searchedBackend = false;
        const model = data.model || {};
        state.modelState = model.state;
        if (data.limits && data.limits.max_upload_mb) {
          maxUploadMB = data.limits.max_upload_mb;
          el.maxSize.textContent = maxUploadMB;
        }
        if (model.state === "ready") {
          setStatus("ready", `Model ready · ${(model.device || "").toUpperCase()}`, model.message);
          el.modelBanner.classList.add("hidden");
        } else if (model.state === "loading" || model.state === "not_loaded") {
          setStatus("loading", "Model loading…", model.message);
          showBanner("The AI model is loading", model.message || "Please wait a moment.");
          next = 5000;
        } else {
          setStatus("error", "Model unavailable", model.message);
          showBanner("The AI model is not available", model.message || "The model could not be loaded.");
          next = 30000;
        }
      } catch {
        // No answer: if the user has not set an address, look for the backend automatically
        if (!localStorage.getItem(API_STORAGE_KEY) && !state.searchedBackend) {
          state.searchedBackend = true;
          if (await findBackend()) return checkHealth();
        }
        state.searchedBackend = false;
        state.modelState = "offline";
        setStatus("offline", "Server offline", `Cannot reach ${apiBase()}`);
        showBanner(
          "Cannot reach the MathOCR server",
          `No answer from ${apiBase()}. Start the backend: open a terminal in the backend folder and run "uvicorn main:app --port 8000" (or double-click run.bat), then refresh this page.`
        );
        next = 15000;
      }
      healthTimer = setTimeout(checkHealth, next);
    }

    // ----------------------------------------------------------------------
    // Choosing an image
    // ----------------------------------------------------------------------
    function showError(message) {
      el.uploadErrorText.textContent = message;
      el.uploadError.classList.remove("hidden");
      // restart the shake animation
      el.uploadError.style.animation = "none";
      void el.uploadError.offsetWidth;
      el.uploadError.style.animation = "";
    }
    const hideError = () => el.uploadError.classList.add("hidden");

    function validateFile(file) {
      if (!file) return "No file was selected.";
      const extension = (file.name.split(".").pop() || "").toLowerCase();
      if (!ALLOWED_EXTENSIONS.includes(extension) && !(file.type || "").startsWith("image/")) {
        return "Unsupported file type. Please choose a PNG, JPG, JPEG, WEBP, BMP, GIF or TIFF image.";
      }
      if (file.size === 0) return "The selected file is empty.";
      if (file.size > maxUploadMB * 1024 * 1024) return `The image is larger than ${maxUploadMB} MB.`;
      return null;
    }

    function selectFile(file) {
      hideError();
      const problem = validateFile(file);
      if (problem) {
        showError(problem);
        toast("File not accepted", problem, "error");
        return;
      }
      if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);
      state.file = file;
      state.previewUrl = URL.createObjectURL(file);

      el.previewImage.onload = () => {
        const { naturalWidth: w, naturalHeight: h } = el.previewImage;
        el.fileDetails.textContent = `${w} × ${h} px · ${formatBytes(file.size)}`;
      };
      el.previewImage.onerror = () => {
        el.fileDetails.textContent = `${formatBytes(file.size)} · preview not available in this browser`;
      };
      el.previewImage.src = state.previewUrl;
      el.fileName.textContent = file.name;
      el.fileDetails.textContent = formatBytes(file.size);

      el.dropzone.classList.add("hidden");
      el.previewBox.classList.remove("hidden");
      el.recognizeBtn.disabled = false;
      // Photo clean-up is useful for camera photos (usually JPEG)
      el.cleanUp.checked = /\.(jpe?g)$/i.test(file.name) && file.size > 300 * 1024;
    }

    function removeFile() {
      if (state.previewUrl) URL.revokeObjectURL(state.previewUrl);
      state.file = null;
      state.previewUrl = null;
      el.fileInput.value = "";
      el.previewImage.removeAttribute("src");
      el.previewBox.classList.add("hidden");
      el.dropzone.classList.remove("hidden");
      el.recognizeBtn.disabled = true;
      hideError();
    }

    el.browseBtn.addEventListener("click", (event) => {
      event.stopPropagation();
      el.fileInput.click();
    });
    el.dropzone.addEventListener("click", () => el.fileInput.click());
    el.dropzone.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        el.fileInput.click();
      }
    });
    el.fileInput.addEventListener("change", () => {
      if (el.fileInput.files.length) selectFile(el.fileInput.files[0]);
    });

    ["dragenter", "dragover"].forEach((name) =>
      el.dropzone.addEventListener(name, (event) => {
        event.preventDefault();
        el.dropzone.classList.add("dragover");
      })
    );
    ["dragleave", "drop"].forEach((name) =>
      el.dropzone.addEventListener(name, (event) => {
        event.preventDefault();
        el.dropzone.classList.remove("dragover");
      })
    );
    el.dropzone.addEventListener("drop", (event) => {
      const file = event.dataTransfer.files && event.dataTransfer.files[0];
      if (file) selectFile(file);
    });
    // Stop the browser from opening images dropped outside the drop zone
    ["dragover", "drop"].forEach((name) => window.addEventListener(name, (event) => event.preventDefault()));

    // Paste a screenshot with Ctrl+V
    document.addEventListener("paste", (event) => {
      if (event.target === el.input || state.busy) return;
      const item = [...(event.clipboardData?.items || [])].find((i) => i.type.startsWith("image/"));
      if (!item) return;
      const blob = item.getAsFile();
      const extension = (blob.type.split("/")[1] || "png").replace("jpeg", "jpg");
      selectFile(new File([blob], `pasted-image.${extension}`, { type: blob.type }));
      toast("Image pasted", "Click Recognize Equation to convert it.", "info");
    });

    el.replaceBtn.addEventListener("click", () => el.fileInput.click());
    el.removeBtn.addEventListener("click", () => {
      removeFile();
      toast("Image removed", "", "info", 2500);
    });

    // ----------------------------------------------------------------------
    // Recognition
    // ----------------------------------------------------------------------
    let elapsedTimer = null;
    let stepTimers = [];

    function setStep(index) {
      el.progressSteps.forEach((item, i) => {
        item.classList.toggle("done", i < index);
        item.classList.toggle("active", i === index);
      });
      el.loadingText.textContent = `${el.progressSteps[index].textContent}…`;
    }

    function startLoading() {
      state.busy = true;
      el.recognizeBtn.classList.add("loading");
      el.recognizeBtn.disabled = true;
      el.replaceBtn.disabled = el.removeBtn.disabled = true;
      el.progressBox.classList.remove("hidden");
      el.scanOverlay.classList.remove("hidden");
      const started = performance.now();
      el.elapsed.textContent = "0.0";
      elapsedTimer = setInterval(() => {
        el.elapsed.textContent = ((performance.now() - started) / 1000).toFixed(1);
      }, 100);
      setStep(0);
      stepTimers = [setTimeout(() => setStep(1), 500), setTimeout(() => setStep(2), 1300)];
    }

    function stopLoading() {
      state.busy = false;
      clearInterval(elapsedTimer);
      stepTimers.forEach(clearTimeout);
      el.recognizeBtn.classList.remove("loading");
      el.recognizeBtn.disabled = !state.file;
      el.replaceBtn.disabled = el.removeBtn.disabled = false;
      el.progressBox.classList.add("hidden");
      el.scanOverlay.classList.add("hidden");
    }

    async function recognize() {
      if (!state.file || state.busy) return;
      hideError();
      startLoading();

      const form = new FormData();
      form.append("image", state.file, state.file.name);
      form.append("clean_up", el.cleanUp.checked ? "true" : "false");

      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 10 * 60 * 1000); // CPU inference can be slow

      try {
        const response = await fetch(`${apiBase()}/api/recognize`, { method: "POST", body: form, signal: controller.signal });
        let data = null;
        try {
          data = await response.json();
        } catch {
          data = null;
        }
        if (!response.ok) {
          const detail = data && typeof data.detail === "string" ? data.detail : `The server answered with error ${response.status}.`;
          throw Object.assign(new Error(detail), { status: response.status });
        }
        setStep(3);
        await new Promise((resolve) => setTimeout(resolve, 250));

        state.currentName = state.file.name.replace(/\.[^.]+$/, "") || "equation";
        showResult(data.latex, {
          seconds: data.seconds,
          device: data.device,
          image: data.image,
          steps: data.preprocessing,
          processedImage: data.processed_image,
        });
        const thumb = await makeThumbnail(state.file);
        addToHistory({ name: state.file.name, latex: data.latex, thumb, width: data.image?.width, height: data.image?.height });
        toast("Equation recognised", `Finished in ${Number(data.seconds).toFixed(1)} s. Check the preview and edit if needed.`, "success");
      } catch (error) {
        let message = error.message;
        if (error.name === "AbortError") message = "The recognition took longer than 10 minutes and was stopped.";
        else if (error instanceof TypeError) message = `Cannot reach the MathOCR server at ${apiBase()}. Is the backend running?`;
        showError(message);
        toast("Recognition failed", message, "error", 6000);
        if (error.status === 503 || error instanceof TypeError) checkHealth();
      } finally {
        clearTimeout(timeout);
        stopLoading();
      }
    }

    el.recognizeBtn.addEventListener("click", recognize);

    // ----------------------------------------------------------------------
    // Results: preview + editor
    // ----------------------------------------------------------------------
    function showResult(latex, info = null) {
      state.original = latex;
      el.emptyState.classList.add("hidden");
      el.results.classList.remove("hidden");
      el.input.value = latex;
      updateEditor();

      // Details about this recognition
      el.resultMeta.innerHTML = "";
      if (info && info.seconds !== undefined) {
        const chips = [
          ["clock", `${Number(info.seconds).toFixed(2)} s`],
          ["cpu", (info.device || "model").toUpperCase()],
        ];
        if (info.image && info.image.width) chips.push(["image", `${info.image.width} × ${info.image.height} px`]);
        chips.push(["brain-circuit", "ericmrib/math-ocr"]);
        el.resultMeta.innerHTML = chips
          .map(([icon, text]) => `<span class="meta-chip"><i data-lucide="${icon}"></i>${escapeHtml(text)}</span>`)
          .join("");
      }

      if (info && info.processedImage) {
        el.processedImage.src = info.processedImage;
        el.stepChips.innerHTML = (info.steps || []).map((s) => `<li>✓ ${escapeHtml(s)}</li>`).join("");
        el.processedPanel.classList.remove("hidden");
      } else {
        el.processedPanel.classList.add("hidden");
      }
      refreshIcons();
      if (window.innerWidth < 1080) el.results.scrollIntoView({ behavior: "smooth", block: "start" });
    }

    function clearResult() {
      state.original = "";
      state.currentHistoryId = null;
      el.input.value = "";
      updateEditor();
      el.results.classList.add("hidden");
      el.emptyState.classList.remove("hidden");
      renderHistory();
    }

    // Syntax highlighting for the LaTeX editor
    const TOKEN = /(%[^\n]*)|(\\(?:[a-zA-Z]+|.))|([{}])|([\^_])|(\d+(?:\.\d+)?)|([=+\-*/<>()[\]|,&])/g;

    function highlightLatex(text) {
      let html = "";
      let last = 0;
      text.replace(TOKEN, (match, comment, command, brace, script, number, operator, offset) => {
        html += escapeHtml(text.slice(last, offset));
        const cls = comment ? "comment" : command ? "cmd" : brace ? "brace" : script ? "script" : number ? "num" : "op";
        html += `<span class="tok-${cls}">${escapeHtml(match)}</span>`;
        last = offset + match.length;
        return match;
      });
      html += escapeHtml(text.slice(last));
      return html + (text.endsWith("\n") || text === "" ? " " : "");
    }

    let renderTimer = null;

    function updateEditor() {
      const latex = el.input.value;
      el.highlight.innerHTML = highlightLatex(latex);
      const lines = latex.split("\n").length;
      el.gutter.textContent = Array.from({ length: lines }, (_, i) => i + 1).join("\n");
      el.charCount.textContent = `${latex.length} character${latex.length === 1 ? "" : "s"}`;
      el.editedBadge.classList.toggle("hidden", !state.original || latex === state.original);

      clearTimeout(renderTimer);
      renderTimer = setTimeout(() => {
        if (!latex.trim()) {
          el.mathOutput.classList.add("placeholder");
          el.mathOutput.textContent = "The rendered equation will appear here.";
          el.latexError.classList.add("hidden");
          return;
        }
        el.mathOutput.classList.remove("placeholder");
        const error = renderMath(latex, el.mathOutput);
        el.latexError.classList.toggle("hidden", !error);
        if (error) {
          el.latexErrorText.textContent = error;
          el.mathOutput.classList.add("placeholder");
          el.mathOutput.textContent = "Fix the LaTeX error to see the preview.";
        }
      }, 120);
      syncScroll();
    }

    function syncScroll() {
      el.highlight.parentElement.scrollTop = el.input.scrollTop;
      el.gutter.scrollTop = el.input.scrollTop;
    }

    el.input.addEventListener("input", () => {
      updateEditor();
      saveEditToHistory();
    });
    el.input.addEventListener("scroll", syncScroll);
    // Keep the highlight layer the same height as the textarea when it is resized
    new ResizeObserver(() => {
      el.highlight.parentElement.style.height = `${el.input.offsetHeight}px`;
    }).observe(el.input);

    async function copyText(text) {
      try {
        await navigator.clipboard.writeText(text);
        return true;
      } catch {
        el.input.focus();
        el.input.select();
        return document.execCommand("copy");
      }
    }

    async function copyLatex() {
      const latex = el.input.value;
      if (!latex.trim()) return toast("Nothing to copy", "The LaTeX editor is empty.", "error");
      (await copyText(latex))
        ? toast("LaTeX copied", "Paste it into Overleaf, Word or your notes.")
        : toast("Copy failed", "Select the code and press Ctrl + C.", "error");
    }

    function downloadTex() {
      const latex = el.input.value.trim();
      if (!latex) return toast("Nothing to download", "The LaTeX editor is empty.", "error");
      const document_ = [
        "% Generated by MathOCR",
        "\\documentclass{article}",
        "\\usepackage{amsmath, amssymb}",
        "\\begin{document}",
        "",
        "\\[",
        latex,
        "\\]",
        "",
        "\\end{document}",
        "",
      ].join("\n");
      const blob = new Blob([document_], { type: "application/x-tex;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = Object.assign(document.createElement("a"), {
        href: url,
        download: `${state.currentName.replace(/[^a-z0-9_-]+/gi, "_") || "equation"}.tex`,
      });
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      toast("Download started", `${link.download} is ready to compile.`);
    }

    $("#copyBtn").addEventListener("click", copyLatex);
    $("#copyMainBtn").addEventListener("click", copyLatex);
    $("#downloadBtn").addEventListener("click", downloadTex);
    $("#selectAllBtn").addEventListener("click", () => {
      el.input.focus();
      el.input.select();
    });
    $("#clearBtn").addEventListener("click", () => {
      el.input.value = "";
      updateEditor();
      el.input.focus();
    });
    $("#resetBtn").addEventListener("click", () => {
      if (!state.original) return toast("No original result", "This code was typed by hand.", "info");
      el.input.value = state.original;
      updateEditor();
      saveEditToHistory();
      toast("Original restored", "The model's original output is back.", "info", 2500);
    });
    $("#clearResultBtn").addEventListener("click", () => {
      clearResult();
      toast("Result cleared", "", "info", 2500);
    });

    function startNewConversion() {
      clearResult();
      removeFile();
      $("#upload").scrollIntoView({ behavior: "smooth", block: "start" });
    }
    $("#newBtn").addEventListener("click", () => {
      startNewConversion();
      el.fileInput.click();
    });
    $("#newConversionNav").addEventListener("click", startNewConversion);
    $("#typeManuallyBtn").addEventListener("click", () => {
      state.currentName = "equation";
      showResult("");
      el.input.focus();
    });

    // ----------------------------------------------------------------------
    // Recent conversions (saved in this browser with localStorage)
    // ----------------------------------------------------------------------
    function loadHistory() {
      try {
        return JSON.parse(localStorage.getItem(HISTORY_KEY)) || [];
      } catch {
        return [];
      }
    }

    function saveHistory(items) {
      // Thumbnails take space; drop the oldest items if the browser storage is full
      while (items.length) {
        try {
          localStorage.setItem(HISTORY_KEY, JSON.stringify(items));
          return;
        } catch {
          items.pop();
        }
      }
      localStorage.removeItem(HISTORY_KEY);
    }

    function makeThumbnail(file) {
      return new Promise((resolve) => {
        const image = new Image();
        const url = URL.createObjectURL(file);
        image.onload = () => {
          const scale = Math.min(1, 320 / image.naturalWidth, 160 / image.naturalHeight);
          const canvas = document.createElement("canvas");
          canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
          canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
          const context = canvas.getContext("2d");
          context.fillStyle = "#fff";
          context.fillRect(0, 0, canvas.width, canvas.height);
          context.drawImage(image, 0, 0, canvas.width, canvas.height);
          URL.revokeObjectURL(url);
          resolve(canvas.toDataURL("image/jpeg", 0.8));
        };
        image.onerror = () => {
          URL.revokeObjectURL(url);
          resolve("");
        };
        image.src = url;
      });
    }

    function addToHistory(entry) {
      const items = loadHistory();
      const item = { id: Date.now().toString(36), date: new Date().toISOString(), original: entry.latex, ...entry };
      items.unshift(item);
      saveHistory(items.slice(0, 12));
      state.currentHistoryId = item.id;
      renderHistory();
    }

    let editSaveTimer = null;
    function saveEditToHistory() {
      if (!state.currentHistoryId) return;
      clearTimeout(editSaveTimer);
      editSaveTimer = setTimeout(() => {
        const items = loadHistory();
        const item = items.find((i) => i.id === state.currentHistoryId);
        if (item) {
          item.latex = el.input.value;
          saveHistory(items);
          renderHistory();
        }
      }, 600);
    }

    function renderHistory() {
      const items = loadHistory();
      el.historyGrid.innerHTML = "";
      el.historyEmpty.classList.toggle("hidden", items.length > 0);
      el.clearHistoryBtn.classList.toggle("hidden", items.length === 0);

      items.forEach((item) => {
        const card = document.createElement("div");
        card.className = `history-card${item.id === state.currentHistoryId ? " current" : ""}`;
        card.tabIndex = 0;
        card.setAttribute("role", "button");
        card.setAttribute("aria-label", `Open ${item.name}`);
        card.innerHTML = `
          <div class="history-thumb checkerboard">${item.thumb ? `<img src="${item.thumb}" alt="" loading="lazy" />` : ""}</div>
          <div class="history-body">
            <div class="history-math"></div>
            <span class="history-name" title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</span>
            <span class="history-date">${new Date(item.date).toLocaleString()}</span>
          </div>
          <button type="button" class="history-delete" aria-label="Delete ${escapeHtml(item.name)}" title="Delete"><i data-lucide="trash-2"></i></button>`;
        const math = card.querySelector(".history-math");
        if (renderMath(item.latex, math)) math.textContent = item.latex;

        const open = () => {
          state.currentHistoryId = item.id;
          state.currentName = item.name.replace(/\.[^.]+$/, "") || "equation";
          showResult(item.original || item.latex);
          el.input.value = item.latex;
          updateEditor();
          renderHistory();
          el.results.scrollIntoView({ behavior: "smooth", block: "start" });
        };
        card.addEventListener("click", open);
        card.addEventListener("keydown", (event) => {
          if (event.key === "Enter") open();
        });
        card.querySelector(".history-delete").addEventListener("click", (event) => {
          event.stopPropagation();
          saveHistory(loadHistory().filter((i) => i.id !== item.id));
          if (state.currentHistoryId === item.id) state.currentHistoryId = null;
          renderHistory();
          toast("Removed from recent conversions", "", "info", 2500);
        });
        el.historyGrid.appendChild(card);
      });
      refreshIcons();
    }

    el.clearHistoryBtn.addEventListener("click", () => {
      if (!window.confirm("Delete all recent conversions saved in this browser?")) return;
      localStorage.removeItem(HISTORY_KEY);
      state.currentHistoryId = null;
      renderHistory();
      toast("Recent conversions cleared", "", "info", 2500);
    });

    // ----------------------------------------------------------------------
    // Server settings dialog
    // ----------------------------------------------------------------------
    function openSettings() {
      el.apiUrlInput.value = localStorage.getItem(API_STORAGE_KEY) || "";
      el.apiUrlInput.placeholder = apiBase();
      el.connectionResult.classList.add("hidden");
      el.settingsModal.classList.remove("hidden");
      setTimeout(() => el.apiUrlInput.focus(), 50);
    }
    const closeSettings = () => el.settingsModal.classList.add("hidden");

    $("#settingsBtn").addEventListener("click", openSettings);
    $("#bannerSettingsBtn").addEventListener("click", openSettings);
    $("#closeSettings").addEventListener("click", closeSettings);
    el.settingsModal.addEventListener("click", (event) => {
      if (event.target === el.settingsModal) closeSettings();
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") closeSettings();
    });

    $("#testConnectionBtn").addEventListener("click", async () => {
      const base = (el.apiUrlInput.value.trim() || apiBase()).replace(/\/+$/, "");
      el.connectionResult.className = "connection-result";
      el.connectionResult.textContent = "Testing…";
      try {
        const response = await fetch(`${base}/api/health`, { cache: "no-store" });
        const data = await response.json();
        el.connectionResult.classList.add("ok");
        el.connectionResult.textContent = `Connected. Model: ${data.model.state}. ${data.model.message || ""}`;
      } catch {
        el.connectionResult.classList.add("bad");
        el.connectionResult.textContent = `No MathOCR server answered at ${base}.`;
      }
    });

    $("#saveSettingsBtn").addEventListener("click", () => {
      const value = el.apiUrlInput.value.trim();
      if (value && !/^https?:\/\//i.test(value)) {
        el.connectionResult.className = "connection-result bad";
        el.connectionResult.textContent = "The address must start with http:// or https://";
        return;
      }
      if (value) localStorage.setItem(API_STORAGE_KEY, value.replace(/\/+$/, ""));
      else localStorage.removeItem(API_STORAGE_KEY);
      closeSettings();
      toast("Settings saved", `Using ${apiBase()}`, "info");
      checkHealth();
    });

    // ----------------------------------------------------------------------
    // Start
    // ----------------------------------------------------------------------
    updateEditor();
    renderHistory();
    checkHealth();
    if (location.hash === "#upload") {
      setTimeout(() => {
        el.dropzone.scrollIntoView({ behavior: "smooth", block: "center" });
        el.dropzone.focus({ preventScroll: true });
      }, 300);
    }
  }

  // ------------------------------------------------------------------------
  // Boot
  // ------------------------------------------------------------------------
  document.addEventListener("DOMContentLoaded", () => {
    refreshIcons();
    setupNavigation();
    setupReveal();
    if (page === "landing") initLanding();
    if (page === "workspace") initWorkspace();
  });
})();