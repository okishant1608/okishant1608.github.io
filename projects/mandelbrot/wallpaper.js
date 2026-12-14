// Shared by cave and the renderer. No styling is applied without a saved PNG.
const wallpaper = (() => {
  function store(action, blob) {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open("cave-wallpaper", 1);
      request.onupgradeneeded = () => request.result.createObjectStore("images");
      request.onerror = () => reject(request.error);
      request.onsuccess = () => {
        const db = request.result;
        const tx = db.transaction("images", action === "get" ? "readonly" : "readwrite");
        const images = tx.objectStore("images");
        const result = action === "put" ? images.put(blob, "active") : images[action]("active");
        tx.oncomplete = () => resolve(result.result);
        tx.onabort = () => reject(tx.error);
        db.close();
      };
    });
  }

  let url;
  const reset = document.createElement("button");
  reset.textContent = "reset background";
  reset.id = "reset-background";
  reset.onclick = async () => {
    try {
      await store("delete");
      show(null);
    } catch { alert("Could not reset the saved background."); }
  };

  function show(blob) {
    if (url) URL.revokeObjectURL(url);
    url = null;
    if (!blob) {
      document.body.style.removeProperty("background");
      reset.remove();
      return;
    }
    url = URL.createObjectURL(blob);
    document.body.style.background =
      'linear-gradient(#0003,#0003), url("' + url + '") center / cover fixed #000';
    (document.querySelector(".cave-banner, .post-content, main") || document.body).append(reset);
  }

  async function refresh() {
    try { show(await store("get")); } catch { /* Browsing still works without storage. */ }
  }
  window.addEventListener("pageshow", refresh);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) refresh();
  });
  return { async apply(blob) { await store("put", blob); show(blob); } };
})();
