const get = id => document.getElementById(id);
const canvas = get("screen");
const controls = get("controls");
const statusLine = get("status");
const presetKey = "cave.mandelbrot.presets.v1";
const inCave = location.pathname.includes("/projects/mandelbrot/");
get("home").hidden = !inCave;

function settings() {
  return {
    x: get("centre-x").valueAsNumber, y: get("centre-y").valueAsNumber,
    zoom: get("zoom").valueAsNumber, iterations: get("iterations").valueAsNumber,
    colour: get("colour").value, w: get("width").valueAsNumber, h: get("height").valueAsNumber
  };
}

function valid(s) {
  return s && [s.x,s.y,s.zoom].every(Number.isFinite) && s.zoom >= 0.1 &&
    Number.isInteger(s.iterations) && s.iterations >= 1 && s.iterations <= 2000 &&
    /^#[0-9a-f]{6}$/i.test(s.colour) &&
    [s.w,s.h].every(n => Number.isInteger(n) && n >= 64 && n <= 8192) &&
    s.w*s.h <= 16777216;
}

function restore(s) {
  if (!valid(s)) throw new Error("Invalid fractal settings.");
  get("centre-x").value = s.x;
  get("centre-y").value = s.y;
  for (const key of ["zoom","iterations","colour"]) get(key).value = s[key];
  get("width").value = s.w;
  get("height").value = s.h;
  get("size").value = s.w + " × " + s.h;
  if (!get("size").value) get("size").value = "custom";
  get("dimensions").hidden = get("size").value !== "custom";
}

const defaults = settings();
let view;
let worker;
let ticket = 0;

function notify(text) {
  statusLine.textContent = text;
}

function png(frame) {
  return new Promise((resolve, reject) => {
    frame.toBlob(blob => blob ? resolve(blob) : reject(new Error("PNG export failed.")), "image/png");
  });
}

// Preview and export share the same framing. Only the pixel count changes.
function draw(action = "preview") {
  if (!controls.reportValidity()) return;
  const s = settings();
  if (!valid(s)) return notify("Use 64–8192 pixels per side, up to 16,777,216 pixels in total.");
  const current = ++ticket;
  worker?.terminate();
  worker = new Worker("worker.js");
  const scale = Math.min(1, 1000/s.w, 600/s.h);
  const w = action === "preview" ? Math.round(s.w*scale) : s.w;
  const h = action === "preview" ? Math.round(s.h*scale) : s.h;
  notify("rendering " + w + " × " + h + "…");
  worker.onerror = () => notify("Could not load the renderer. Open the project through a web server.");
  worker.onmessage = async ({data}) => {
    if (current !== ticket) return;
    worker.terminate();
    if (data.error) return notify(data.error);
    try {
      const frame = document.createElement("canvas");
      frame.width = w;
      frame.height = h;
      frame.getContext("2d").putImageData(new ImageData(data.pixels, w, h), 0, 0);
      canvas.width = Math.round(s.w*scale);
      canvas.height = Math.round(s.h*scale);
      canvas.getContext("2d").drawImage(frame, 0, 0, canvas.width, canvas.height);
      view = s;
      if (action === "preview") return notify("export size " + s.w + " × " + s.h);
      const blob = await png(frame);
      if (current !== ticket) return;
      if (action === "download") {
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = "mandelbrot-" + w + "x" + h + ".png";
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 60000);
        notify("png ready · " + w + " × " + h);
      } else {
        await wallpaper.apply(blob);
        notify("background saved in this browser · use reset background to undo");
      }
    } catch (err) { notify("Could not finish. " + err.message); }
  };
  worker.postMessage({...s, w, h});
}

controls.onsubmit = event => { event.preventDefault(); draw(); };
controls.onreset = event => {
  event.preventDefault();
  restore(defaults);
  get("presets").value = "";
  get("delete").disabled = true;
  get("link").hidden = true;
  history.replaceState(null, "", location.pathname);
  draw();
};
get("size").onchange = () => {
  const custom = get("size").value === "custom";
  get("dimensions").hidden = !custom;
  if (custom) return;
  const [w,h] = get("size").value.split(" × ");
  get("width").value = w;
  get("height").value = h;
  draw();
};
canvas.onclick = event => {
  if (!view) return;
  const rect = canvas.getBoundingClientRect();
  const step = 2 / (view.zoom * rect.height);
  get("centre-x").value = view.x + (event.clientX - rect.left - rect.width/2)*step;
  get("centre-y").value = view.y - (event.clientY - rect.top - rect.height/2)*step;
  get("zoom").value = view.zoom*2;
  draw();
};
get("download").onclick = () => draw("download");
get("apply").onclick = () => draw("apply");

const presets = get("presets");
let saved = [];
function showPresets(selected = "") {
  presets.length = 1;
  saved.forEach(({name}, i) => presets.add(new Option(name, String(i))));
  presets.value = selected;
  get("delete").disabled = selected === "";
}
function saveList(items, selected) {
  try {
    localStorage.setItem(presetKey, JSON.stringify(items));
    saved = items;
    showPresets(selected);
    notify("presets updated in this browser");
  } catch { notify("Browser storage unavailable. Use copy link instead."); }
}
try {
  const items = JSON.parse(localStorage.getItem(presetKey) || "[]");
  saved = items.filter(item => typeof item?.name === "string" && valid(item.settings));
  showPresets();
} catch { saved = []; }

get("save").onclick = () => {
  const s = settings();
  if (!valid(s)) return notify("Check the settings before saving.");
  const name = prompt("Name this view")?.trim();
  if (!name) return;
  const index = saved.findIndex(item => item.name === name);
  if (index >= 0 && !confirm("Replace this preset?")) return;
  const items = [...saved];
  const position = index < 0 ? items.length : index;
  items[position] = {name, settings:s};
  saveList(items, String(position));
};
presets.onchange = () => {
  get("delete").disabled = !presets.value;
  if (!presets.value) return;
  restore(saved[presets.value].settings);
  draw();
};
get("delete").onclick = () => {
  if (presets.value && confirm("Delete this preset?"))
    saveList(saved.filter((_, i) => String(i) !== presets.value), "");
};

get("share").onclick = async () => {
  const s = settings();
  if (!valid(s)) return notify("Check the settings before sharing.");
  const url = new URL(location.href);
  url.search = new URLSearchParams(s);
  url.hash = "";
  const link = get("link");
  link.value = url.href;
  link.hidden = false;
  link.select();
  const local = ["localhost","127.0.0.1","[::1]"].includes(url.hostname);
  const note = local ? " · local preview only" : "";
  try {
    await navigator.clipboard.writeText(url.href);
    notify("link copied" + note);
  } catch { notify("copy the selected link" + note); }
};
document.addEventListener("input", event => {
  if (event.target !== get("link")) get("link").hidden = true;
});

const params = new URLSearchParams(location.search);
if (params.has("zoom")) {
  const s = {};
  for (const key of Object.keys(defaults))
    s[key] = key === "colour" ? params.get(key) : Number(params.get(key) ?? NaN);
  if (valid(s)) restore(s);
}
draw();
