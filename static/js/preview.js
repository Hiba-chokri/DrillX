import {createWaterfall, joinSpectra, nearestRow} from './waterfall.js';

// This overview only reads the supplied S5 recording. Opening a sample run is a separate action.
const curves = {
  GR_API: {name: 'GR (candidate)', unit: 'API', color: '#ff7842'},
  K_pct: {name: 'Potassium', unit: '%', color: '#86bcff'},
  U_ppm: {name: 'Uranium', unit: 'ppm', color: '#84dbaa'},
  Th_ppm: {name: 'Thorium', unit: 'ppm', color: '#ffa2a1'},
};
const present = value => typeof value === 'number' && Number.isFinite(value);
const number = (value, places = 2) => value.toLocaleString('en-US', {minimumFractionDigits: places, maximumFractionDigits: places});
const reading = (row, key) => present(row[key]) ? `${number(row[key])}\u00a0${curves[key].unit}` : 'No reading';
const total = counts => number(counts.reduce((sum, n) => sum + n, 0), 0);
const metres = row => `${row.depth_m.toFixed(2)}\u00a0m`;

export function initPreview(api) {
  const $ = selector => document.querySelector(selector);
  const view = $('#upload-view');
  const strip = $('#preview');
  const trace = strip.querySelector('.trace');
  const range = $('#trace-range');
  const survey = view.querySelector('.survey');
  const cut = $('#cut');
  const plot = $('#waterfall');
  const selection = {selected: null};  // the sample ID shared with Open sample
  let rows, deepest, ceiling, waterfall, field = 'GR_API', index = 0;
  let spectra = null, request = null;  // one fetch per page session, kept in memory
  let inspecting = false, introduced = false, frame = 0;
  const height = value => 89 - value / ceiling * 85;

  // Every control calls this. The sample ID is the only selection state.
  function choose(next) {
    index = Math.min(rows.length - 1, Math.max(0, next));
    const row = rows[index], value = row[field], curve = curves[field];
    selection.selected = row.sample;
    range.value = index;
    range.setAttribute('aria-valuetext', `Sample ${row.sample}, ${metres(row)}, ${curve.name} ${reading(row, field)}`);
    const position = `${100 * row.depth_m / deepest}%`;
    strip.style.setProperty('--x', position);
    strip.style.setProperty('--y', present(value) ? `${height(value) / 90 * 100}%` : '50%');
    strip.classList.toggle('gap', !present(value));
    survey.style.setProperty('--position', position);
    $('#trace-name').textContent = $('#cut-name').textContent = curve.name;
    $('#trace-value').textContent = $('#cut-value').textContent = reading(row, field);
    $('#trace-depth').textContent = $('#pin-depth').textContent = $('#cut-depth').textContent = metres(row);
    $('#cut-sample').textContent = `#${row.sample}`;
    $('#load-sample').title = `Open S5 at sample ${row.sample}, ${metres(row)}`;
    const counts = spectra?.get(row.sample);
    $('#cut-counts').textContent = counts ? total(counts) : counts === null ? 'No packet' : request ? 'Reading…' : 'Not loaded';
    $('#cut-note').textContent = explain(row, counts);
    cut.classList.toggle('missing', counts === null);
    if (inspecting && !frame) frame = requestAnimationFrame(() => { frame = 0; drawSelection(); });
  }

  // Why a peak can be real, and why a gap needs a look. Every figure comes from the recording.
  function explain(row, counts) {
    if (counts === undefined) return '';
    if (counts === null) {
      const kept = ['K_pct', 'U_ppm', 'Th_ppm'].filter(key => present(row[key]));
      const list = kept.map(key => `${key.split('_')[0]}\u00a0${reading(row, key)}`).join(', ');
      return `Counts and GR are unknown here, not zero. ${list ? `${list} were kept. ` : ''}Check the run.`;
    }
    if (index === peakIndex()) {
      const beside = [rows[index - 1], rows[index + 1]].filter(near => near && present(near.GR_API));
      const broad = beside.length && beside.every(near => near.GR_API > row.GR_API * .75);
      return `Largest candidate GR, from ${total(counts)} counts. ` + (broad
        ? `The next depths read ${beside.map(near => number(near.GR_API, 0)).join(' and ')} API, so this rise may be real.`
        : 'The next depths read much lower, so check it as a possible spike.');
    }
    const most = Math.max(...counts);
    return `Tallest channel: ${counts.indexOf(most)}, with ${most} counts. Open sample continues at this depth.`;
  }

  function peakIndex() {
    return rows.reduce((best, row, i) => present(row.GR_API) && !(rows[best]?.GR_API >= row.GR_API) ? i : best, -1);
  }

  function drawCurve(key) {
    field = key;
    view.style.setProperty('--curve', curves[key].color);
    for (const button of strip.querySelectorAll('[data-curve]')) {
      button.setAttribute('aria-pressed', String(button.dataset.curve === key));
    }
    ceiling = Math.max(...rows.map(row => row[key])) || 1;
    // Split at missing readings. A gap must never become a zero in the trace.
    let line = '', area = '', segment = '', first, last;
    function flush() {
      if (!segment) return;
      line += segment;
      area += segment + 'L' + last + ' 90H' + first + 'Z';
      segment = '';
    }
    for (const row of rows) {
      if (row[key] == null) { flush(); continue; }
      last = (row.depth_m / deepest * 1000).toFixed(2);
      if (!segment) first = last;
      segment += (segment ? 'L' : 'M') + last + ' ' + height(row[key]).toFixed(2);
    }
    flush();
    $('#trace-line').setAttribute('d', line);
    $('#trace-area').setAttribute('d', area);
    choose(index);
  }

  function drawSelection() {
    if (!inspecting || view.hidden || !plot.clientWidth) return;
    waterfall.select(index);
    cut.style.setProperty('--guide', `${plot.offsetTop + waterfall.guide(index)}px`);
  }

  function drawPlot() {
    if (inspecting && !view.hidden && waterfall.resize()) drawSelection();
  }

  // Line the two ridge masks up with the photograph behind them.
  function alignMasks() {
    const photo = view.querySelector('.landscape').getBoundingClientRect(), edge = cut.getBoundingClientRect();
    cut.style.setProperty('--ridge-x', `${photo.left - edge.left}px`);
    cut.style.setProperty('--ridge-y', `${photo.top - edge.top}px`);
    cut.style.setProperty('--ridge-w', `${photo.width}px`);
    cut.style.setProperty('--ridge-h', `${photo.height}px`);
  }

  // On narrow screens the plot takes space above the strip. Keep the strip under the finger.
  function holdStrip(change) {
    const before = strip.getBoundingClientRect().top;
    change();
    const moved = strip.getBoundingClientRect().top - before;
    if (Math.abs(moved) > 1) window.scrollBy({top: moved, behavior: 'instant'});
  }

  function reveal({focus = false} = {}) {
    if (inspecting) return;
    inspecting = introduced = true;
    if (cut.hidden) holdStrip(() => { cut.hidden = false; });
    drawPlot();
    alignMasks();
    cut.getBoundingClientRect();  // commit the closed state, so the cut can open from it
    view.classList.add('inspecting');
    $('#reveal-spectra').setAttribute('aria-expanded', 'true');
    if (focus) $('#hide-spectra').focus({preventScroll: true});
    loadSpectra();
  }

  async function hide() {
    if (!inspecting) return;
    inspecting = false;
    const returnFocus = cut.contains(document.activeElement) || document.activeElement === document.body;
    alignMasks();
    view.classList.remove('inspecting');
    $('#reveal-spectra').setAttribute('aria-expanded', 'false');
    $('#cut-status').textContent = `Spectra hidden. Still at ${metres(rows[index])}.`;
    await Promise.allSettled(cut.getAnimations({subtree: true}).map(animation => animation.finished));
    if (inspecting) return;  // opened again before the cut had closed
    holdStrip(() => { cut.hidden = true; });
    if (returnFocus) $('#reveal-spectra').focus({preventScroll: true});
  }

  function showMessage(text, retry = false) {
    $('#cut-message').hidden = !text;
    $('#cut-message p').textContent = text;
    $('#retry-spectra').hidden = !retry;
    $('#find-gap').disabled = !spectra;
  }

  async function loadSpectra() {
    if (spectra || request) return;
    showMessage('Reading the raw packets…');
    try {
      request = api('/api/sample/spectra');
      choose(index);
      spectra = joinSpectra(rows, await request);
      waterfall.load(spectra);
      showMessage('');
      // The answer can arrive after the user has left or hidden the plot. It is kept for later.
      choose(index);
      drawPlot();
      if (inspecting) $('#cut-status').textContent = `Spectra shown. ${$('#cut-note').textContent}`;
    } catch {
      spectra = null;
      showMessage('The raw packets could not be read. The curves below still work.', true);
      $('#cut-status').textContent = 'The raw packets could not be read.';
    } finally {
      request = null;
      if (!spectra) choose(index);
    }
  }

  function scrub(next) {
    choose(next);
    if (!introduced) reveal();
  }

  // Follow a pointer across an element. On a touch screen a tap selects, a sideways drag scrubs
  // the strip, and a vertical swipe is left to scroll the page.
  function follow(element, pick) {
    let origin = null, dragging = false;
    element.addEventListener('pointerdown', event => {
      if (event.button || event.target.closest('button')) return;
      origin = event;
      dragging = event.pointerType !== 'touch';
      element.setPointerCapture(event.pointerId);
      if (dragging) pick(event);
    });
    element.addEventListener('pointermove', event => {
      if (!origin || event.pointerId !== origin.pointerId) return;
      if (!dragging) {
        const across = Math.abs(event.clientX - origin.clientX), along = Math.abs(event.clientY - origin.clientY);
        if (Math.max(across, along) < 5) return;
        if (element !== trace || along >= across) { origin = null; return; }
        dragging = true;
      }
      pick(event);
    });
    element.addEventListener('click', event => {
      if (event.detail && !event.target.closest('button')) pick(event);
    });
    for (const type of ['pointerup', 'pointercancel']) element.addEventListener(type, () => { origin = null; });
  }

  function connect() {
    range.max = rows.length - 1;
    for (const depth of [0, 5, 10, 15, 20, deepest]) {
      const tick = document.createElement('span');
      tick.style.left = (depth / deepest * 100) + '%';
      tick.textContent = depth === deepest ? depth.toFixed(2) + ' m' : depth;
      strip.querySelector('.trace-axis').append(tick);
    }
    for (const button of strip.querySelectorAll('[data-curve]')) {
      button.addEventListener('click', () => drawCurve(button.dataset.curve));
    }
    range.addEventListener('input', () => scrub(Number(range.value)));
    for (const type of ['keydown', 'blur']) range.addEventListener(type, () => { delete trace.dataset.pointer; });
    follow(trace, event => {
      const box = trace.getBoundingClientRect();
      trace.dataset.pointer = '';  // the focus ring is for keys
      range.focus({preventScroll: true});
      scrub(nearestRow(rows, (event.clientX - box.left) / box.width * deepest));
    });
    follow(plot, event => choose(nearestRow(rows, waterfall.depthAt(event.clientY - plot.getBoundingClientRect().top))));
    $('#reveal-spectra').addEventListener('click', () => reveal({focus: true}));
    $('#hide-spectra').addEventListener('click', hide);
    $('#retry-spectra').addEventListener('click', loadSpectra);
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape' && inspecting && !view.hidden && !document.querySelector('dialog[open]')) hide();
    });
    $('#find-peak').addEventListener('click', () => {
      const peak = peakIndex();
      if (peak >= 0) { index = peak; drawCurve('GR_API'); }
      $('#cut-status').textContent = peak < 0 ? 'No GR reading is available.' : `${metres(rows[index])}. ${$('#cut-note').textContent}`;
    });
    $('#find-gap').addEventListener('click', () => {
      const gap = rows.findIndex(row => spectra?.get(row.sample) === null);
      if (gap >= 0) choose(gap); else $('#cut-note').textContent = 'Every sample in this recording has a raw packet.';
      $('#cut-status').textContent = gap < 0 ? $('#cut-note').textContent : `${metres(rows[index])}. ${$('#cut-note').textContent}`;
    });
    new ResizeObserver(drawPlot).observe(plot);
  }

  async function load() {
    const offline = $('#preview-offline');
    try {
      const data = await api('/api/sample/preview');
      if (!Array.isArray(data) || !data.length || !data.every(row => present(row.depth_m))) throw new Error('Invalid preview.');
      rows = data;
      deepest = rows[rows.length - 1].depth_m;
      waterfall = createWaterfall(plot, rows);
      connect();
      $('#preview-detail').textContent = rows.length + ' samples · ' + deepest.toFixed(2) + ' m';
      index = Math.round(rows.length * 0.69);
      drawCurve('GR_API');
      strip.hidden = survey.hidden = false;
      offline.hidden = true;
    } catch {
      // An unavailable sample must not prevent a user from uploading their own data.
      strip.hidden = survey.hidden = true;
      offline.hidden = false;
    }
  }
  $('#retry-preview').addEventListener('click', load);
  load();
  return selection;
}
