const finder = document.querySelector('.finder');
const filter = document.querySelector('#filter');
const groups = [...document.querySelectorAll('.group')].map(group => ({
  section: group,
  headingCount: group.querySelector('h3 span'),
  navigation: document.querySelector(`.categories a[href="#${group.id}"]`),
  rows: [...group.querySelectorAll('.repository')].map(element => ({
    element,
    text: element.textContent.toLocaleLowerCase(),
  })),
}));

function filterProjects() {
  const terms = filter.value.trim().toLocaleLowerCase().split(/\s+/);
  let total = 0;
  for (const {section, headingCount, navigation, rows} of groups) {
    let count = 0;
    for (const {element, text} of rows) {
      const matches = terms.every(term => text.includes(term));
      element.hidden = !matches;
      if (matches) count++;
    }
    section.hidden = navigation.hidden = count === 0;
    navigation.querySelector('span').textContent = headingCount.textContent = count;
    total += count;
  }
  document.querySelector('#result-count').textContent =
    total + (total === 1 ? ' repository' : ' repositories');
  document.querySelector('#empty').hidden = total !== 0;
}
finder.hidden = false;
finder.addEventListener('submit', event => event.preventDefault());
filter.addEventListener('input', filterProjects);
document.querySelector('#clear').addEventListener('click', () => {
  filter.value = '';
  filterProjects();
  filter.focus();
});

const siteMap = document.querySelector('#site-map');
const mapToggle = document.querySelector('#map-toggle');
const viewport = siteMap.querySelector('.map-viewport');
const graph = siteMap.querySelector('.map-graph');
let offset = {x: 0, y: 0};
let drag;
function moveMap(x, y) {
  const limitX = viewport.clientWidth / 3;
  const limitY = viewport.clientHeight / 3;
  offset.x = Math.min(limitX, Math.max(-limitX, x));
  offset.y = Math.min(limitY, Math.max(-limitY, y));
  graph.style.transform = `translate(${offset.x}px,${offset.y}px)`;
}
mapToggle.setAttribute('aria-haspopup', 'dialog');
mapToggle.addEventListener('click', event => {
  event.preventDefault();
  siteMap.showModal();
  moveMap(0, 0);
  document.querySelector('#close-map').focus();
});
document.querySelector('#recenter').addEventListener('click', () => moveMap(0, 0));
document.querySelector('#close-map').addEventListener('click', () => siteMap.close());
siteMap.addEventListener('click', event => {
  if (event.target.closest('a')) siteMap.close();
  if (event.target === siteMap) {
    const box = siteMap.getBoundingClientRect();
    if (event.clientX < box.left || event.clientX > box.right ||
        event.clientY < box.top || event.clientY > box.bottom) siteMap.close();
  }
});
viewport.addEventListener('pointerdown', event => {
  if (event.target.closest('a') || event.button !== 0) return;
  drag = {x: event.clientX - offset.x, y: event.clientY - offset.y};
  viewport.setPointerCapture(event.pointerId);
});
viewport.addEventListener('pointermove', event => {
  if (drag) moveMap(event.clientX - drag.x, event.clientY - drag.y);
});
viewport.addEventListener('lostpointercapture', () => { drag = null; });

const control = document.querySelector('.motion');
const systemMotion = matchMedia('(prefers-reduced-motion: reduce)');
const storageKey = 'after-hours-motion';
let preference;
try { preference = localStorage.getItem(storageKey); } catch {}
let version = 0;
let stopScene;
async function applyMotion() {
  const currentVersion = ++version;
  stopScene?.();
  stopScene = undefined;
  const enabled = preference ? preference === 'on' : !systemMotion.matches;
  document.documentElement.dataset.motion = enabled ? 'on' : 'off';
  control.hidden = false;
  control.setAttribute('aria-pressed', String(enabled));
  control.textContent = 'Motion ' + (enabled ? 'on' : 'off');
  if (!enabled) return;
  try {
    const {startScene} = await import('./nocturne.mjs');
    if (currentVersion !== version) return;
    const stop = await startScene(document.querySelector('#nocturne-stage'));
    if (currentVersion === version) stopScene = stop;
    else stop();
  } catch {
    // The static board and directory work independently of the animation.
    if (currentVersion === version) {
      document.documentElement.dataset.motion = 'off';
      control.hidden = true;
    }
  }
}
control.addEventListener('click', () => {
  preference = document.documentElement.dataset.motion === 'on' ? 'off' : 'on';
  try { localStorage.setItem(storageKey, preference); } catch {}
  applyMotion();
});
systemMotion.addEventListener('change', () => { if (!preference) applyMotion(); });
requestAnimationFrame(() => {
  if ('requestIdleCallback' in window) requestIdleCallback(applyMotion, {timeout: 1200});
  else setTimeout(applyMotion, 100);
});
