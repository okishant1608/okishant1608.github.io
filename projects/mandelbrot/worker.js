// Keep expensive C renders off the page's event loop.
const moduleReady = fetch("mandelbrot.wasm").then(async response => {
  if (!response.ok) throw new Error("WebAssembly failed to load.");
  const { instance } = await WebAssembly.instantiate(await response.arrayBuffer());
  return instance.exports;
});

onmessage = async ({data}) => {
  try {
    const {render, memory, free_pixels} = await moduleReady;
    const {w, h, x, y, zoom, iterations, colour} = data;
    const rgb = colour.slice(1).match(/../g).map(hex => parseInt(hex, 16));
    const ptr = render(w, h, x, y, zoom, iterations, ...rgb);
    if (!ptr) throw new Error("Could not render. Try a smaller image.");
    try {
      // Transfer a copy so the next C frame can reuse the same buffer.
      const pixels = new Uint8ClampedArray(memory.buffer, ptr, w*h*4).slice();
      postMessage({pixels}, [pixels.buffer]);
    } finally {
      free_pixels(ptr);
    }
  } catch (error) {
    postMessage({error: error.message});
  }
};
