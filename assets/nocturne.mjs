// Nocturne-v2.0.0, arf-io/nocturne-sdk@11319d3274b3a1a529a75c243d190b841bcd0028.
let inkModule;

function loadModule() {
  if (!inkModule) {
    inkModule = (async () => {
      const response = await fetch(new URL('./vendor/nocturne-ink.wasm', import.meta.url));
      if (!response.ok) throw new Error('Nocturne module returned ' + response.status);
      const {instance} = await WebAssembly.instantiate(await response.arrayBuffer());
      return instance.exports;
    })().catch(error => {
      inkModule = undefined;
      throw error;
    });
  }
  return inkModule;
}

function hex(rgb) {
  return '#' + (rgb & 0xffffff).toString(16).padStart(6, '0');
}

// The SDK chooses the occupied cells, their colours, and the individual twinkle curves.
// The host keeps only occupied positions and paints them at six frames per second.
export async function startScene(canvas) {
  const sdk = await loadModule();
  const context = canvas.getContext('2d');
  const root = document.documentElement;
  if (!context) return () => {};

  let stars = [];
  let width = 0;
  let height = 0;
  let timer;
  let lastInk = -Infinity;
  let stopped = false;
  const origin = performance.now();

  function layout() {
    width = Math.max(1, Math.round(canvas.clientWidth));
    height = Math.max(1, Math.round(canvas.clientHeight));
    canvas.width = width;
    canvas.height = height;
    stars = [];
    // On very large screens bound the number of sampled cells per frame.
    const spacing = Math.max(17, Math.ceil(Math.sqrt(width * height / 5500)));
    for (let y = 0; y < height / spacing; y++) {
      for (let x = 0; x < width / spacing; x++) {
        const sample = sdk.afterhours_star(x, y, 0);
        if (!sample) continue;
        stars.push({
          x, y,
          left: x * spacing + (x * 11 + y * 3) % spacing,
          top: y * spacing + (x * 7 + y * 13) % spacing,
          color: hex(sample)
        });
      }
    }
  }

  function draw() {
    clearTimeout(timer);
    if (stopped || document.hidden || root.dataset.motion === 'off') return;
    if (width !== Math.round(canvas.clientWidth) || height !== Math.round(canvas.clientHeight)) layout();
    const elapsed = performance.now() - origin;
    context.clearRect(0, 0, width, height);
    for (const star of stars) {
      const sample = sdk.afterhours_star(star.x, star.y, elapsed);
      context.globalAlpha = (sample >>> 24) / 255;
      context.fillStyle = star.color;
      context.fillRect(star.left, star.top, 1, 1);
    }
    context.globalAlpha = 1;
    if (elapsed - lastInk >= 500) {
      const phase = (elapsed / 900) % 360;
      const colors = [51, 88, 128, 174, 212].map(angle => hex(sdk.afterhours_ink(angle + phase)));
      root.style.setProperty('--nocturne-ink', 'linear-gradient(105deg, ' + colors.join(', ') + ')');
      lastInk = elapsed;
    }
    timer = setTimeout(draw, 166);
  }

  document.addEventListener('visibilitychange', draw);
  draw();
  return function stop() {
    stopped = true;
    clearTimeout(timer);
    document.removeEventListener('visibilitychange', draw);
    context.clearRect(0, 0, width, height);
    root.style.removeProperty('--nocturne-ink');
  };
}
