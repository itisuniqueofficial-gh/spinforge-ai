window.SpinForgeUpload = { uploadId: null };

document.addEventListener("DOMContentLoaded", () => {
  const input = document.getElementById("imageInput");
  const dropZone = document.querySelector("[data-drop-zone]");
  const previewWrap = document.querySelector("[data-preview-wrap]");
  const preview = document.querySelector("[data-image-preview]");
  const message = document.querySelector("[data-upload-message]");
  const changeButton = document.querySelector("[data-change-file]");
  const generateButton = document.getElementById("generateButton");

  if (!input || !dropZone) return;

  const setMessage = (text, type = "") => {
    message.textContent = text;
    message.className = `message ${type}`.trim();
  };

  const uploadFile = async (file) => {
    if (!file) return;
    if (!/^image\/(jpeg|png|webp)$/.test(file.type)) {
      setMessage("Please upload a JPG, JPEG, PNG, or WEBP image.", "error");
      return;
    }

    preview.src = URL.createObjectURL(file);
    previewWrap.hidden = false;
    dropZone.hidden = true;
    setMessage("Uploading image...", "");
    generateButton.disabled = true;

    const formData = new FormData();
    formData.append("image", file);

    try {
      const response = await fetch("/api/upload", { method: "POST", body: formData });
      const data = await response.json();
      if (!data.success) throw new Error(data.message || "Upload failed");
      window.SpinForgeUpload.uploadId = data.upload_id;
      setMessage(data.message, "success");
      generateButton.disabled = false;
    } catch (error) {
      window.SpinForgeUpload.uploadId = null;
      setMessage(error.message, "error");
    }
  };

  input.addEventListener("change", () => uploadFile(input.files[0]));
  changeButton?.addEventListener("click", () => input.click());

  ["dragenter", "dragover"].forEach((eventName) => {
    dropZone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropZone.classList.add("dragging");
    });
  });

  ["dragleave", "drop"].forEach((eventName) => {
    dropZone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropZone.classList.remove("dragging");
    });
  });

  dropZone.addEventListener("drop", (event) => uploadFile(event.dataTransfer.files[0]));
});
