function syncTheme() {
  try {
    const frame = window.frameElement;
    if (!frame) return;
    const style = window.parent.getComputedStyle(frame);
    const root = document.documentElement.style;
    for (const token of ["primary-background-color", "card-background-color", "primary-text-color",
                         "secondary-text-color", "divider-color", "primary-color", "error-color"]) {
      const key = "--" + token;
      const value = style.getPropertyValue(key).trim();
      if (value && CSS.supports("color", value)) root.setProperty(key, value);
      else root.removeProperty(key);
    }
    const dark = window.parent.document.querySelector("home-assistant")?.hass?.themes?.darkMode;
    if (typeof dark === "boolean") root.colorScheme = dark ? "dark" : "light";
  } catch {
    // When the parent is inaccessible, the CSS follows the device theme.
  }
}
syncTheme();
window.addEventListener("focus", syncTheme);
window.matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change", syncTheme);

async function smallerPhoto(file) {
  const url = URL.createObjectURL(file);
  try {
    const image = new Image();
    image.src = url;
    await image.decode();
    const scale = Math.min(1, 1600 / Math.max(image.naturalWidth, image.naturalHeight));
    if (scale === 1 && file.size < 512 * 1024) return null;
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(image.naturalWidth * scale));
    canvas.height = Math.max(1, Math.round(image.naturalHeight * scale));
    const context = canvas.getContext("2d", {alpha: false});
    context.fillStyle = "#fff";
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    return await new Promise(resolve => canvas.toBlob(resolve, "image/jpeg", .84));
  } finally {
    URL.revokeObjectURL(url);
  }
}

const form = document.getElementById("firing");
if (form && "FormDataEvent" in window && typeof form.requestSubmit === "function") {
  let ready = false;
  form.addEventListener("submit", async event => {
    if (ready) return;
    const file = form.elements.photo.files[0];
    if (!file) return;
    event.preventDefault();
    const button = form.querySelector("button");
    button.disabled = true;
    try {
      const compressed = await smallerPhoto(file);
      if (compressed && compressed.size < file.size && file === form.elements.photo.files[0]) {
        form.addEventListener("formdata", e => e.formData.set("photo", compressed, "cone.jpg"), {once: true});
      }
    } catch {
      // The server can process HEIC even when this browser can't decode it.
    } finally {
      button.disabled = false;
      ready = true;
      form.requestSubmit();
      ready = false;
    }
  });
}
