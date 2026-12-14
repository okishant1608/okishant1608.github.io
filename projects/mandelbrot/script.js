const get = id => document.getElementById(id);
const canvas = get("screen");
const controls = get("controls");
const statusLine = get("status");
const presetKey = "cave.mandelbrot.presets.v1";
const inCave = location.pathname.includes("/projects/mandelbrot/");
get("home").hidden = !inCave;

const formats = {
  desktop: [[1600,1200], [1920,1080], [2560,1440], [3840,2160]],
  phone: [[1080,2400,"android"], [1080,1920,"standard"], [1440,3200,"android hd"], [1179,2556,"iphone"]]
};
const scenes = {
  island: [-0.5, 0.6, 0.36, 40],
  valley: [-0.743643887, 0.131826, 1000, 600],
  lightning: [-0.1011, 0.9563, 80, 100],
  moon: [-0.16, 1.1, 1.6, 60]
};
let mode = "desktop";
const lastSize = {desktop:[1600,1200], phone:[1080,2400], custom:[1600,1200]};

function inferredMode(w,h) {
  return Object.keys(formats).find(key => formats[key].some(([a,b]) => a===w && b===h)) || "custom";
}

function setFormat(next, w, h) {
  mode = next;
  lastSize[mode] = [w,h];
  const phone = mode === "phone";
  document.querySelector("main").classList.toggle("phone", phone);
  document.querySelectorAll("[data-mode]").forEach(button =>
    button.setAttribute("aria-pressed", button.dataset.mode === mode));
  get("phone-tools").hidden = !phone;
  get("clock").hidden = !phone || !get("show-clock").checked;
  get("sizes").hidden = mode === "custom";
  get("dimensions").hidden = mode !== "custom";
  const options = (formats[mode] || []).map(([a,b,name]) =>
    new Option((name ? name + " · " : "") + a + " × " + b, a + "x" + b));
  get("size").replaceChildren(...options);
  const value = w + "x" + h;
  if (phone && inferredMode(w,h) !== "phone")
    get("size").add(new Option("custom · " + w + " × " + h, value));
  get("size").value = value;
  get("width").value = w;
  get("height").value = h;
  get("frame").style.setProperty("--phone-width", (65*w/h) + "vh");
}

function updateClock() {
  get("clock").textContent = new Date().toLocaleTimeString([], {
    hour:"2-digit",minute:"2-digit",hourCycle:"h23"
  });
}
updateClock();
setInterval(updateClock, 15000);
get("show-clock").onchange = () => { get("clock").hidden = !get("show-clock").checked; };
get("scene").onchange = () => {
  const scene = scenes[get("scene").value];
  if (!scene) return;
  ["centre-x","centre-y","zoom","iterations"].forEach((id,i) => get(id).value = scene[i]);
  draw();
};
function move(direction) {
  const y = get("centre-y");
  y.value = y.valueAsNumber + direction * 0.16 / get("zoom").valueAsNumber;
  get("scene").value = "";
  draw();
}
get("up").onclick = () => move(-1);
get("down").onclick = () => move(1);
document.querySelectorAll("[data-mode]").forEach(button => {
  button.onclick = () => {
    if (mode === button.dataset.mode) return;
    if (mode === "custom" && valid(settings())) lastSize.custom = [settings().w, settings().h];
    const next = button.dataset.mode;
    setFormat(next, ...lastSize[next]);
    draw();
  };
});
get("size").onchange = () => {
  setFormat(mode, ...get("size").value.split("x").map(Number));
  draw();
};
get("match").onclick = () => {
  let w = Math.round(screen.width * devicePixelRatio);
  let h = Math.round(screen.height * devicePixelRatio);
  if (mode === "phone" && w > h) [w,h] = [h,w];
  if (!valid({...defaults,w,h})) return notify("Estimated " + w + " × " + h + " exceeds export limits. Choose a smaller size.");
  setFormat(mode === "phone" ? "phone" : "custom", w, h);
  draw();
};
setFormat("desktop",1600,1200);

function settings() {
  return {
    mode, x: get("centre-x").valueAsNumber, y: get("centre-y").valueAsNumber,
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
  const next = s.mode === "custom" || (s.mode === "phone" && s.w <= s.h)
    ? s.mode : inferredMode(s.w,s.h);
  setFormat(next, s.w, s.h);
  get("scene").value = "";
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
  get("link").hidden = true;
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

controls.oninput = () => get("scene").value = "";
controls.onsubmit = event => { event.preventDefault(); draw(); };
controls.onreset = event => {
  event.preventDefault();
  get("show-clock").checked = false;
  restore(defaults);
  get("presets").value = "";
  get("delete").disabled = true;
  get("link").hidden = true;
  history.replaceState(null, "", location.pathname);
  draw();
};
canvas.onclick = event => {
  if (!view) return;
  get("scene").value = "";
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
    s[key] = ["colour","mode"].includes(key) ? params.get(key) : Number(params.get(key) ?? NaN);
  if (valid(s)) restore(s);
}
draw();
