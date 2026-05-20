const REQUIRED_COUNT = 3;
const TARGET_EDGE = 500;
const MAX_IMAGE_BYTES = 3 * 1024 * 1024;
const ACCEPTED_TYPES = ["image/png", "image/jpeg", "image/webp"];

const form = document.querySelector("#generatorForm");
const slots = Array.from(document.querySelectorAll(".slot"));
const files = Array(REQUIRED_COUNT).fill(null);
const apiKeyInput = document.querySelector("#apiKey");
const rememberKeyInput = document.querySelector("#rememberKey");
const notesInput = document.querySelector("#notes");
const generateButton = document.querySelector("#generateButton");
const clearButton = document.querySelector("#clearButton");
const statusLine = document.querySelector("#statusLine");
const resultImage = document.querySelector("#resultImage");
const emptyPreview = document.querySelector("#emptyPreview");
const downloadLink = document.querySelector("#downloadLink");
const savedPath = document.querySelector("#savedPath");
const modelPill = document.querySelector("#modelPill");

init();

async function init() {
  bindSlots();
  bindForm();

  try {
    const response = await fetch("/api/config");
    const config = await response.json();
    modelPill.textContent = config.imageModel || "gpt-image-2";
    if (config.hasApiKey) {
      apiKeyInput.placeholder = "저장된 키 사용 중";
    }
  } catch {
    modelPill.textContent = "gpt-image-2";
  }
}

function bindSlots() {
  slots.forEach((slot, index) => {
    const input = slot.querySelector("input");
    input.addEventListener("change", () => {
      const [file] = input.files || [];
      if (file) {
        setSlotFile(index, file);
      }
    });

    slot.addEventListener("dragover", (event) => {
      event.preventDefault();
      slot.classList.add("dragging");
    });

    slot.addEventListener("dragleave", () => {
      slot.classList.remove("dragging");
    });

    slot.addEventListener("drop", (event) => {
      event.preventDefault();
      slot.classList.remove("dragging");
      const [file] = event.dataTransfer.files || [];
      if (file) {
        setSlotFile(index, file);
      }
    });
  });
}

function bindForm() {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!files.every(Boolean)) {
      setStatus("사진 3장을 모두 채워줘.", "error");
      return;
    }

    setBusy(true);
    setStatus("gpt-image-2가 8가지 행동을 그리는 중...", "");

    try {
      const payload = {
        images: files.map(({ dataUrl, name, size, type, width, height }) => ({
          dataUrl,
          name,
          size,
          type,
          width,
          height,
        })),
        notes: notesInput.value,
        apiKey: apiKeyInput.value.trim(),
        rememberKey: rememberKeyInput.checked,
      };

      const response = await fetch("/api/generate", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(payload),
      });
      const data = await response.json();
      if (!response.ok) {
        throw new Error(data.error || "생성에 실패했어.");
      }

      showResult(data);
      setStatus("완성. 이제 이 강아지, 바탕화면에 뛰어들 준비 됐다.", "ok");
      if (apiKeyInput.value.trim() && rememberKeyInput.checked) {
        apiKeyInput.value = "";
        apiKeyInput.placeholder = "저장된 키 사용 중";
      }
    } catch (error) {
      setStatus(error.message || String(error), "error");
    } finally {
      setBusy(false);
    }
  });

  clearButton.addEventListener("click", () => {
    files.fill(null);
    slots.forEach(resetSlot);
    resultImage.hidden = true;
    resultImage.removeAttribute("src");
    emptyPreview.hidden = false;
    downloadLink.hidden = true;
    savedPath.textContent = "";
    setStatus("", "");
    updateSubmitState();
  });
}

async function setSlotFile(index, file) {
  try {
    const processed = await prepareImage(file);
    files[index] = processed;
    renderSlot(index, processed);
    setStatus(`${file.name} 압축 완료: ${processed.width}x${processed.height}px`, "ok");
  } catch (error) {
    files[index] = null;
    resetSlot(slots[index]);
    setStatus(error.message || String(error), "error");
  } finally {
    updateSubmitState();
  }
}

async function prepareImage(file) {
  if (!ACCEPTED_TYPES.includes(file.type)) {
    throw new Error("PNG, JPG, WebP만 가능해.");
  }

  const image = await loadImage(file);
  const targetSize = fitToTargetEdge(image.naturalWidth, image.naturalHeight);
  const compressed = await resizeToJpeg(image, targetSize);

  URL.revokeObjectURL(image.src);

  if (compressed.size > MAX_IMAGE_BYTES) {
    throw new Error("500px로 줄였는데도 3MB를 넘었어.");
  }

  return {
    name: renameAsJpeg(file.name),
    type: "image/jpeg",
    size: compressed.size,
    width: targetSize.width,
    height: targetSize.height,
    originalWidth: image.naturalWidth,
    originalHeight: image.naturalHeight,
    dataUrl: compressed.dataUrl,
  };
}

function loadImage(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("이미지를 읽을 수 없어."));
    };
    image.src = url;
  });
}

function fitToTargetEdge(width, height) {
  const scale = TARGET_EDGE / Math.max(width, height);
  return {
    width: Math.max(1, Math.round(width * scale)),
    height: Math.max(1, Math.round(height * scale)),
  };
}

async function resizeToJpeg(image, targetSize) {
  const canvas = document.createElement("canvas");
  canvas.width = targetSize.width;
  canvas.height = targetSize.height;

  const ctx = canvas.getContext("2d", { alpha: false });
  ctx.fillStyle = "#fffaf2";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(image, 0, 0, canvas.width, canvas.height);

  for (const quality of [0.88, 0.78, 0.68, 0.58]) {
    const blob = await canvasToBlob(canvas, "image/jpeg", quality);
    if (blob.size <= MAX_IMAGE_BYTES) {
      return {
        dataUrl: await blobToDataUrl(blob),
        size: blob.size,
      };
    }
  }

  const blob = await canvasToBlob(canvas, "image/jpeg", 0.5);
  return {
    dataUrl: await blobToDataUrl(blob),
    size: blob.size,
  };
}

function canvasToBlob(canvas, type, quality) {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => {
        if (blob) {
          resolve(blob);
        } else {
          reject(new Error("이미지 압축에 실패했어."));
        }
      },
      type,
      quality,
    );
  });
}

function blobToDataUrl(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error("압축 이미지를 읽을 수 없어."));
    reader.readAsDataURL(blob);
  });
}

function renderSlot(index, file) {
  const slot = slots[index];
  const thumb = slot.querySelector(".thumb");
  const title = slot.querySelector(".slot-title");
  const meta = slot.querySelector(".slot-meta");

  thumb.style.backgroundImage = `url("${file.dataUrl}")`;
  title.textContent = `사진 ${index + 1}`;
  meta.textContent = `${file.width}x${file.height} · ${formatBytes(file.size)}`;
  slot.classList.add("filled");
}

function resetSlot(slot, index = slots.indexOf(slot)) {
  const input = slot.querySelector("input");
  const thumb = slot.querySelector(".thumb");
  const title = slot.querySelector(".slot-title");
  const meta = slot.querySelector(".slot-meta");

  input.value = "";
  thumb.style.backgroundImage = "";
  title.textContent = `사진 ${index + 1}`;
  meta.textContent = "auto 500px · 3MB↓";
  slot.classList.remove("filled");
}

function updateSubmitState() {
  generateButton.disabled = !files.every(Boolean);
}

function showResult(data) {
  resultImage.src = data.image;
  resultImage.hidden = false;
  emptyPreview.hidden = true;
  downloadLink.href = data.image;
  downloadLink.download = data.filename || "ex-bf-dog-sprite-sheet.png";
  downloadLink.hidden = false;
  savedPath.textContent = data.savedTo || "";
}

function setBusy(value) {
  document.body.classList.toggle("busy", value);
  generateButton.disabled = value || !files.every(Boolean);
  clearButton.disabled = value;
}

function setStatus(message, type) {
  statusLine.textContent = message;
  statusLine.className = `status ${type || ""}`.trim();
}

function formatBytes(bytes) {
  if (bytes < 1024 * 1024) {
    return `${Math.max(1, Math.round(bytes / 1024))}KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)}MB`;
}

function renameAsJpeg(name) {
  return name.replace(/\.[^.]+$/, "") + "-500px.jpg";
}
