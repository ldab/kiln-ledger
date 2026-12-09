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

for (const select of document.querySelectorAll("select[data-choice]")) {
  const dialog = document.getElementById("add-" + select.dataset.choice);
  if (!dialog || typeof dialog.showModal !== "function") continue;
  const add = select.querySelector('option[value="add"]');
  const choiceForm = dialog.querySelector("form");
  const cancel = dialog.querySelector(".cancel-choice");
  const submit = dialog.querySelector('button[type="submit"]');
  const error = dialog.querySelector('[role="alert"]');
  let previous = select.value;
  add.hidden = false;
  select.addEventListener("change", () => {
    if (select.value !== "add") {
      previous = select.value;
      return;
    }
    select.value = previous;
    choiceForm.reset();
    error.hidden = true;
    dialog.showModal();
  });
  cancel.addEventListener("click", () => dialog.close());
  dialog.addEventListener("cancel", event => {
    if (submit.disabled) event.preventDefault();
  });
  dialog.addEventListener("close", () => select.focus());
  choiceForm.addEventListener("submit", async event => {
    event.preventDefault();
    submit.disabled = cancel.disabled = true;
    error.hidden = true;
    try {
      const response = await fetch(choiceForm.action, {
        method: "POST",
        headers: {Accept: "application/json"},
        body: new URLSearchParams(new FormData(choiceForm)),
      });
      const data = await response.json();
      if (!response.ok) {
        error.textContent = data.error || "Could not save this option. Try again.";
        error.hidden = false;
        return;
      }
      if (!Array.from(select.options).some(option => option.value === data.id)) {
        const name = data.value.replaceAll("\n", " · ");
        const label = name.length > 100 ? name.slice(0, 97) + "…" : name;
        select.add(new Option(label, data.id), add);
      }
      previous = select.value = data.id;
      if (select.dataset.choice === "kiln") document.getElementById("save-firing").disabled = false;
      dialog.close();
    } catch {
      error.textContent = "Could not save this option. Check the connection and try again.";
      error.hidden = false;
    } finally {
      submit.disabled = cancel.disabled = false;
    }
  });
}

const viewer = document.getElementById("photo-viewer");
if (viewer && typeof viewer.showModal === "function") {
  let openedFrom;
  const image = viewer.querySelector("img");
  viewer.querySelector(".close-photo").addEventListener("click", () => viewer.close());
  viewer.addEventListener("close", () => {
    image.removeAttribute("src");
    openedFrom?.focus({preventScroll: true});
  });
  document.querySelector(".records").addEventListener("click", event => {
    const link = event.target.closest("a.photo");
    if (!link || event.defaultPrevented || event.button !== 0 ||
        event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    openedFrom = link;
    image.alt = link.querySelector("img").alt;
    image.src = link.href;
    viewer.showModal();
  });
}
