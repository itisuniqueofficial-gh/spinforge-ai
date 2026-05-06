document.addEventListener("DOMContentLoaded", () => {
  const els = {
    imageInput: document.getElementById("imageInput"),
    dropZone: document.querySelector("[data-drop-zone]"),
    uploadPlaceholder: document.getElementById("uploadPlaceholder"),
    uploadPreviewWrap: document.getElementById("uploadPreviewWrap"),
    uploadPreview: document.getElementById("uploadPreview"),
    uploadMeta: document.getElementById("uploadMeta"),
    uploadStatus: document.getElementById("uploadStatus"),
    resultEmpty: document.getElementById("resultEmpty"),
    progressCard: document.getElementById("progressCard"),
    progressStep: document.getElementById("progressStep"),
    progressFill: document.getElementById("progressFill"),
    progressPercent: document.getElementById("progressPercent"),
    resultVideoWrap: document.getElementById("resultVideoWrap"),
    resultVideo: document.getElementById("resultVideo"),
    resultActions: document.getElementById("resultActions"),
    errorBox: document.getElementById("errorBox"),
    errorText: document.getElementById("errorText"),
    generateBtn: document.getElementById("generateBtn"),
    resetBtn: document.getElementById("resetBtn"),
    downloadBtn: document.getElementById("downloadBtn"),
    generateStatus: document.getElementById("generateStatus"),
    colorPicker: document.getElementById("backgroundColorPicker"),
    colorText: document.getElementById("backgroundColor")
  };
  const state = { uploadedFile: null, uploadedId: null, isGenerating: false, videoUrl: null, error: null, progress: 0 };
  const MAX_UPLOAD_BYTES = 12 * 1024 * 1024;
  let controller = null;
  let progressTimer = null;
  const steps = [{ at: 10, text: "Validating image" }, { at: 25, text: "Preparing background" }, { at: 40, text: "Detecting object" }, { at: 70, text: "Creating stable frames" }, { at: 90, text: "Combining video" }, { at: 100, text: "Finalizing video" }];

  function formatBytes(bytes) { return `${(bytes / 1024 / 1024).toFixed(2)} MB`; }
  function message(el, text, type = "") { el.textContent = text; el.className = `message ${type}`.trim(); }
  function setProgress(value, text) { state.progress = Math.max(0, Math.min(100, Math.round(value))); els.progressFill.style.width = `${state.progress}%`; els.progressPercent.textContent = `${state.progress}%`; els.progressStep.textContent = text || (steps.find(s => state.progress <= s.at) || steps[steps.length - 1]).text; }

  function renderUIState() {
    els.uploadPlaceholder.hidden = Boolean(state.uploadedFile);
    els.uploadPreviewWrap.hidden = !state.uploadedFile;
    els.uploadMeta.hidden = !state.uploadedFile;
    els.generateBtn.disabled = !state.uploadedId || state.isGenerating;
    els.resultEmpty.hidden = state.isGenerating || Boolean(state.videoUrl) || Boolean(state.error);
    els.progressCard.hidden = !state.isGenerating;
    els.resultVideoWrap.hidden = !state.videoUrl || state.isGenerating;
    els.resultActions.hidden = !state.videoUrl || state.isGenerating;
    els.errorBox.hidden = !state.error || state.isGenerating;
    if (state.error) els.errorText.textContent = state.error;
    if (state.videoUrl) { els.resultVideo.src = `${state.videoUrl}?t=${Date.now()}`; els.downloadBtn.href = state.videoUrl; els.downloadBtn.download = "spinforge-360-video.mp4"; }
  }

  async function fetchWithTimeout(url, options, timeout = 180000) { controller = new AbortController(); const timer = setTimeout(() => controller.abort(), timeout); try { return await fetch(url, { ...options, signal: controller.signal }); } finally { clearTimeout(timer); controller = null; } }
  async function readJson(response) { const text = await response.text(); try { return JSON.parse(text); } catch { throw new Error(text || `HTTP ${response.status}`); } }
  function startProgress() { clearInterval(progressTimer); setProgress(0, "Validating image"); progressTimer = setInterval(() => { if (state.progress < 90) setProgress(state.progress + 1); }, 650); }
  async function finishProgress() { clearInterval(progressTimer); for (let p = state.progress; p <= 100; p += 2) { setProgress(p, "Finalizing video"); await new Promise(r => setTimeout(r, 18)); } }

  async function uploadFile(file) {
    if (!file || state.isGenerating) return;
    state.videoUrl = null; state.error = null; state.uploadedId = null; state.uploadedFile = null;
    if (!/^image\/(jpeg|png|webp)$/.test(file.type)) { message(els.uploadStatus, "Invalid file type. Use JPG, PNG, or WEBP.", "error"); renderUIState(); return; }
    if (file.size > MAX_UPLOAD_BYTES) { message(els.uploadStatus, `File too large (${formatBytes(file.size)}). Maximum is 12MB.`, "error"); renderUIState(); return; }
    state.uploadedFile = file; els.uploadPreview.src = URL.createObjectURL(file); els.uploadMeta.textContent = `${file.name} • ${formatBytes(file.size)}`; message(els.uploadStatus, "Uploading image..."); renderUIState();
    const form = new FormData(); form.append("image", file);
    try { const res = await fetchWithTimeout("/api/upload", { method: "POST", body: form }, 30000); const data = await readJson(res); if (!res.ok || !data.success) throw new Error(data.message || "Upload failed"); state.uploadedId = data.upload_id; message(els.uploadStatus, "Image uploaded successfully.", "success"); }
    catch (err) { state.uploadedId = null; state.error = null; message(els.uploadStatus, err.name === "AbortError" ? "Upload timed out." : err.message, "error"); }
    renderUIState();
  }

  function payload() { return { image_id: state.uploadedId, style: document.getElementById("style").value, remove_background: document.getElementById("removeBackground").value === "true", background_color: els.colorText.value, duration: document.getElementById("duration").value, fps: document.getElementById("fps").value, direction: document.getElementById("direction").value, quality: document.getElementById("quality").value }; }

  async function generate() {
    if (!state.uploadedId || state.isGenerating) return;
    state.isGenerating = true; state.videoUrl = null; state.error = null; message(els.generateStatus, ""); renderUIState(); startProgress();
    try { const res = await fetchWithTimeout("/api/generate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload()) }); const data = await readJson(res); if (!res.ok || !data.success) throw new Error(data.message || "Generation failed"); await finishProgress(); state.videoUrl = data.video_url; message(els.generateStatus, `${data.message} (${data.frame_count} frames).`, "success"); }
    catch (err) { clearInterval(progressTimer); state.error = err.name === "AbortError" ? "Generation timed out. Try 720p or shorter duration." : err.message; message(els.generateStatus, state.error, "error"); }
    finally { state.isGenerating = false; renderUIState(); }
  }

  function reset() { controller?.abort(); clearInterval(progressTimer); state.uploadedFile = null; state.uploadedId = null; state.isGenerating = false; state.videoUrl = null; state.error = null; els.imageInput.value = ""; els.uploadPreview.removeAttribute("src"); els.resultVideo.removeAttribute("src"); els.resultVideo.load(); message(els.uploadStatus, ""); message(els.generateStatus, ""); renderUIState(); }

  els.imageInput.addEventListener("change", () => uploadFile(els.imageInput.files[0]));
  els.generateBtn.addEventListener("click", generate);
  els.resetBtn.addEventListener("click", reset);
  els.colorPicker.addEventListener("input", () => { els.colorText.value = els.colorPicker.value; });
  els.colorText.addEventListener("input", () => { if (/^#[0-9A-Fa-f]{6}$/.test(els.colorText.value)) els.colorPicker.value = els.colorText.value; });
  ["dragenter", "dragover"].forEach(name => els.dropZone.addEventListener(name, e => { e.preventDefault(); els.dropZone.classList.add("dragging"); }));
  ["dragleave", "drop"].forEach(name => els.dropZone.addEventListener(name, e => { e.preventDefault(); els.dropZone.classList.remove("dragging"); }));
  els.dropZone.addEventListener("drop", e => uploadFile(e.dataTransfer.files[0]));
  window.addEventListener("beforeunload", () => controller?.abort());
  renderUIState();
});
