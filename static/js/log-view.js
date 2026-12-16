// Depth views of the Review screen. The four tracks and the spectrum heat map use the same frame:
// one ruler, one orange line and one way to pick a depth. The app owns the selected sample.
export const present = value => typeof value === 'number' && Number.isFinite(value);
export const fmt = (value, places=2) => value == null ? '—' : Number(value).toLocaleString('en-US', {minimumFractionDigits: places, maximumFractionDigits: places});

export function nice(value) {
  if (value <= 0) return 1;
  const p = 10 ** Math.floor(Math.log10(value)), v = value / p;
  return (v <= 1 ? 1 : v <= 2 ? 2 : v <= 2.5 ? 2.5 : v <= 5 ? 5 : 10) * p;
}

/** Track scales use finer steps than `nice`, so a curve fills its track. */
function scaleEnd(value) {
  const p = 10 ** Math.floor(Math.log10(value));
  return [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find(step => value <= step * p * 1.0001) * p;
}

/** Smallest 1, 2 or 5 × 10ⁿ step that leaves at least `gap` pixels between labels. */
export function tickStep(span, pixels, gap=44) {
  for (let e = -4; ; e++) for (const m of [1, 2, 5]) {
    const step = m * 10 ** e;
    if (step * pixels >= gap * span) return step;
  }
}

export function depthDomain(...lists) {
  let min = Infinity, max = -Infinity;
  for (const rows of lists) for (const {depth_m} of rows) {
    min = Math.min(min, depth_m);
    max = Math.max(max, depth_m);
  }
  const pad = max > min ? (max - min) * .015 : .5;
  return {min: min - pad, max: max + pad};
}

/** Row whose recorded depth is closest. `order` lists row indices from shallow to deep. */
export function nearestIndex(order, rows, depth) {
  let low = 0, high = order.length - 1;
  while (low < high) {
    const middle = (low + high) >> 1;
    if (rows[order[middle]].depth_m < depth) low = middle + 1; else high = middle;
  }
  const above = order[low - 1], below = order[low];
  return low && depth - rows[above].depth_m <= rows[below].depth_m - depth ? above : below;
}

/** Depths covered by the sample at position `p`: halfway to each neighbour. */
function reach(order, rows, p) {
  const at = q => rows[order[q]]?.depth_m, depth = at(p), up = at(p - 1), down = at(p + 1);
  const edge = order.length < 2 ? .025 : (down === undefined ? depth - up : down - depth) / 2;
  return [up === undefined ? depth - edge : (up + depth) / 2, down === undefined ? depth + edge : (depth + down) / 2];
}

/** Neighbouring samples without a reading. Zero is a reading. */
export function gapRuns(order, rows, key) {
  const runs = [];
  let run = null;
  order.forEach((index, p) => {
    if (present(rows[index][key])) { run = null; return; }
    const [from, to] = reach(order, rows, p);
    if (!run) runs.push(run = {from, to, rows: []});
    run.to = to;
    run.rows.push(index);
  });
  return runs;
}

export function heatColor(value) {
  const stops = [[22,44,57],[50,120,123],[128,178,154],[216,215,133],[244,223,176]];
  const t = Math.min(3.99999, Math.max(0, value) * 4), i = Math.floor(t), f = t - i;
  return stops[i].map((c, k) => Math.round(c + (stops[i + 1][k] - c) * f));
}

export const spectrumPeak = rows => rows.reduce((most, row) => row ? row.reduce((a, b) => Math.max(a, b), most) : most, 0);

/** Outline of one spectrum in a W × H box. Each channel sits at the centre of its heat map column. */
export function spectrumPath(values, peak, W, H) {
  return values.map((v, i) => `${i ? 'L' : 'M'}${((i + .5) / values.length * W).toFixed(1)} ${(H - v / peak * H).toFixed(1)}`).join('');
}

/** Short reading for the phone bar. A missing reading is said in words; zero is a reading. */
export const briefReading = value => present(value) ? fmt(value, Math.abs(value) >= 1000 ? 0 : Math.abs(value) >= 100 ? 1 : 2) : 'No reading';

/** Table cell: a dash keeps the column calm, and assistive technology hears what it means. */
export const readingCell = (value, places=2) => present(value) ? fmt(value, places) : '<span aria-hidden="true">—</span><span class="sr-only">No reading</span>';

/**
 * What the PNG and the printed report show: raw spectra first, then stabilized, else nothing.
 * The title and the note never name a spectrum that the run does not have.
 */
export function exportSpectrum({spectra=[], stabilized=[]}) {
  const recorded = list => list.filter(values => Array.isArray(values) && values.length).length;
  const total = Math.max(spectra.length, stabilized.length);
  const kind = recorded(spectra) ? 'spectra' : recorded(stabilized) ? 'stabilized' : null;
  if (!kind) return {kind, values: null, available: 0, total, title: 'Spectral data not available', note: 'This run has no raw or stabilized spectra, so no heat map is shown. The four curves are not affected.'};
  const word = kind === 'spectra' ? 'raw' : 'stabilized', values = kind === 'spectra' ? spectra : stabilized, available = recorded(values), missing = total - available;
  const notes = kind === 'stabilized' ? ['This run has no raw spectra.'] : [];
  if (missing) notes.push(`${missing} of ${total} samples ${missing === 1 ? 'has' : 'have'} no ${word} spectrum. Gaps are white with an orange mark at the left edge. They are not zero counts.`);
  return {kind, values, available, total, title: `Original ${word} spectrum`, note: notes.join(' ')};
}

/** Heat map for the PNG and the printed report. Only recorded spectra are coloured; gaps are hatched. */
export function paintHeatmap(ctx, W, H, {values, rows, order, bounds}) {
  const recorded = i => Array.isArray(values[i]) && values[i].length > 0, y = depth => (depth - bounds.min) / (bounds.max - bounds.min) * H;
  ctx.fillStyle = '#f3f4f2';
  ctx.fillRect(0, 0, W, H);
  const top = Math.log1p(spectrumPeak(values)) || 1;
  order.forEach((index, p) => {
    if (!recorded(index)) return;
    const row = values[index], [from, to] = reach(order, rows, p), start = y(from), height = Math.max(1, y(to) - start);
    row.forEach((value, j) => {
      ctx.fillStyle = `rgb(${heatColor(Math.log1p(value) / top).join(',')})`;
      ctx.fillRect(j / row.length * W, start, Math.ceil(W / row.length), height);
    });
  });
  // A gap keeps its true height, so it never hides the recorded spectra beside it. The mark makes a thin one easy to find.
  for (const run of gapRuns(order, rows.map((row, i) => ({depth_m: row.depth_m, value: recorded(i) ? 1 : null})), 'value')) {
    const start = y(run.from), height = Math.max(1, y(run.to) - start);
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, start, W, height);
    if (height >= 6) {
      ctx.save();
      ctx.beginPath();
      ctx.rect(0, start, W, height);
      ctx.clip();
      ctx.strokeStyle = '#8a9298';
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      for (let x = -height; x < W; x += 9) { ctx.moveTo(x, start + height); ctx.lineTo(x + height, start); }
      ctx.stroke();
      ctx.restore();
    }
    ctx.fillStyle = '#e2521f';
    ctx.fillRect(0, start + height / 2 - 2, 14, 4);
  }
}

/** Samples to move for a key press. Down and right go deeper. */
export function depthKey(event) {
  if (event.altKey || event.ctrlKey || event.metaKey) return 0;
  return {ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1, PageDown: 20, PageUp: -20, End: Infinity, Home: -Infinity}[event.key] || 0;
}

const hatch = (runs, y, left, width, label) => runs.map(run => {
  const height = Math.max(5, y(run.to) - y(run.from)), top = (y(run.from) + y(run.to) - height) / 2;
  return `<div class="gap" style="left:${left}px;width:${width}px;top:${top}px;height:${height}px">${runs.length < 4 ? `<span>${label}</span>` : ''}</div>`;
}).join('');

function depthFrame(root, {pick, step, draw}) {
  const rule = root.querySelector('.rule'), field = root.querySelector('.field');
  const line = root.querySelector('.depth-line'), tag = root.querySelector('.depth-tag'), ticks = root.querySelector('.rule svg');
  let scale = null, labels = [], size = '';
  const y = depth => (depth - scale.min) / (scale.max - scale.min) * scale.height;
  const choose = event => {
    const box = field.getBoundingClientRect();
    pick(scale.min + (event.clientY - box.top) / box.height * (scale.max - scale.min));
  };
  for (const part of [rule, field]) {
    part.addEventListener('pointerdown', event => {
      // A finger on the curves scrolls the page. It picks with a tap, or by dragging the ruler.
      if (event.button || !scale || (part === field && event.pointerType !== 'mouse')) return;
      part.setPointerCapture(event.pointerId);
      choose(event);
    });
    part.addEventListener('pointermove', event => { if (part.hasPointerCapture(event.pointerId)) choose(event); });
  }
  rule.addEventListener('mousedown', event => { event.preventDefault(); field.focus({preventScroll: true}); });
  field.addEventListener('click', event => { if (scale && event.pointerType !== 'mouse') choose(event); });
  field.addEventListener('keydown', event => {
    const sideways = /Left|Right/.test(event.key) && root.scrollWidth > root.clientWidth;
    const move = sideways ? 0 : depthKey(event);
    if (move) { event.preventDefault(); step(move); }
  });
  const measure = () => `${field.clientWidth}x${field.clientHeight}`;
  const layout = () => {
    size = measure();
    if (field.clientWidth && field.clientHeight) draw(field.clientWidth, field.clientHeight);
    else scale = null;  // hidden: draw again when it is shown
  };
  new ResizeObserver(() => { if (size !== measure()) layout(); }).observe(field);
  return {
    field, y, layout,
    get ready() { return Boolean(scale); },
    /** Viewport position of the orange line, or null while the view is hidden. */
    get lineY() { return scale && line.offsetParent ? line.getBoundingClientRect().top : null; },
    setScale({min, max}, height, flagged) {
      scale = {min, max, height};
      const major = tickStep(max - min, height, 40), parts = /^2/.test(major.toExponential()) ? 4 : 5, minor = major / parts, W = rule.clientWidth, values = [];
      let marks = '';
      for (let n = Math.ceil(min / minor - 1e-9); n * minor <= max; n++) {
        const at = y(n * minor).toFixed(1), whole = n % parts === 0;
        marks += `M${W - (whole ? 9 : 5)} ${at}H${W}`;
        if (whole) values.push([n / parts * major || 0, at]);
      }
      const flags = flagged.map(depth => `M${W} ${y(depth).toFixed(1)}l-8 -4v8z`).join('');
      const places = Math.max(0, -Math.floor(Math.log10(major)));
      ticks.innerHTML = `<path d="${marks}" stroke="currentColor"/>${values.map(([value, at]) => `<text x="${W - 14}" y="${at}" dy=".35em" text-anchor="end">${fmt(value, places)}</text>`).join('')}<path class="flag-marks" d="${flags}"/>`;
      labels = [...ticks.querySelectorAll('text')].map((el, i) => [el, Number(values[i][1])]);
      return values.map(([, at]) => at);
    },
    mark(depth, position, count, text) {
      const at = y(depth);
      line.style.transform = `translateY(${at}px)`;
      line.classList.toggle('low', at > scale.height - 4);
      line.classList.toggle('high', at < 32);
      tag.style.transform = `translateY(${at}px)`;
      tag.textContent = fmt(depth);
      for (const [el, top] of labels) el.style.opacity = Math.abs(top - at) < 19 ? 0 : 1;
      field.setAttribute('aria-valuemax', count - 1);
      field.setAttribute('aria-valuenow', position);
      field.setAttribute('aria-valuetext', text);
    },
  };
}

/** Four curves on one depth axis. The line carries a reading for each curve. */
export function createTracks(root, curves, handlers) {
  const heads = root.querySelector('.track-heads'), svg = root.querySelector('.curves'), gaps = root.querySelector('.gaps'), line = root.querySelector('.depth-line');
  heads.innerHTML = curves.map(c => `<div class="track-head" style="--curve:${c.color}"><strong>${c.name}</strong>${c.candidate ? '<em>candidate</em>' : ''}<div class="track-scale"><span></span><span></span></div></div>`).join('');
  line.innerHTML = curves.map(c => `<i style="--curve:${c.color}"></i><span class="reading"></span>`).join('');
  const dots = [...line.querySelectorAll('i')], readings = [...line.querySelectorAll('.reading')], cells = [...heads.children];
  let data = null, selected = 0, tracks = [], ys = [];
  const frame = depthFrame(root, {...handlers, draw});

  function draw(W, H) {
    if (!data) return;
    const {raw, rows, order, errors} = data;
    const grid = frame.setScale(depthDomain(raw, rows), H, order.filter(i => data.flagged(rows[i])).map(i => rows[i].depth_m));
    const y = frame.y, recorded = raw.slice().sort((a, b) => a.depth_m - b.depth_m);
    const changed = raw.some((r, i) => r.depth_m !== rows[i].depth_m || curves.some(c => r[c.key] !== rows[i][c.key]));
    ys = order.map(i => y(rows[i].depth_m));
    let art = `<path d="${grid.map(at => `M0 ${at}H${W}`).join('')}" class="grid"/>`, empty = '';
    tracks = curves.map((curve, j) => {
      const left = cells[j].offsetLeft, width = cells[j].offsetWidth, band = errors && !curve.candidate, error = `${curve.key}_err`;
      let low = 0, high = 1;
      const widen = v => { if (present(v)) { low = Math.min(low, v); high = Math.max(high, v); } };
      for (const r of [...raw, ...rows]) widen(r[curve.key]);
      if (band) for (const r of raw) if (present(r[curve.key]) && present(r[error])) { widen(r[curve.key] + r[error]); widen(r[curve.key] - r[error]); }
      const min = low < 0 ? -scaleEnd(-low) : 0, max = scaleEnd(high * 1.06);
      const x = v => left + (v - min) / (max - min) * width;
      const path = list => {
        let d = '', pen = 'M';
        for (const r of list) if (present(r[curve.key])) { d += `${pen}${x(r[curve.key]).toFixed(1)} ${y(r.depth_m).toFixed(1)}`; pen = 'L'; } else pen = 'M';
        return d;
      };
      for (let k = 0; k <= 4; k++) art += `<path d="M${(left + width * k / 4).toFixed(1)} 0V${H}" class="grid"/>`;
      if (min < 0) art += `<path d="M${x(0).toFixed(1)} 0V${H}" class="zero"/>`;
      if (band) {
        let group = [];
        const close = () => {
          if (group.length) art += `<path class="band" style="fill:${curve.color}" d="M${[...group.map(r => `${x(r[curve.key] + r[error]).toFixed(1)} ${y(r.depth_m).toFixed(1)}`), ...group.reverse().map(r => `${x(r[curve.key] - r[error]).toFixed(1)} ${y(r.depth_m).toFixed(1)}`)].join('L')}Z"/>`;
          group = [];
        };
        for (const r of recorded) if (present(r[curve.key]) && present(r[error])) group.push(r); else close();
        close();
      }
      if (changed) art += `<path class="original" d="${path(recorded)}"/>`;
      art += `<path class="curve" stroke="${curve.color}" d="${path(order.map(i => rows[i]))}"/>`;
      const some = rows.some(r => present(r[curve.key]));
      empty += some ? hatch(gapRuns(order, rows, curve.key), y, left, width, 'No reading') : `<p style="left:${left}px;width:${width}px">No data</p>`;
      const [from, to] = cells[j].querySelectorAll('.track-scale span');
      from.textContent = some ? fmt(min, min % 1 ? 1 : 0) : '';
      to.textContent = some ? `${fmt(max, max % 1 ? 1 : 0)} ${curve.unit}` : curve.unit;
      return {left, width, side: 'right', x, xs: order.map(i => present(rows[i][curve.key]) ? x(rows[i][curve.key]) - left : null)};
    });
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`);
    svg.innerHTML = art;
    gaps.innerHTML = empty;
    select(selected);
  }

  /** Put the reading on the side of the track where it hides fewer points. */
  function place(track, position, wide) {
    const top = ys[position] < 32 ? ys[position] : ys[position] - 27, count = {left: 0, right: 0};
    const look = p => {
      if (ys[p] < top - 2 || ys[p] > top + 29 || p < 0 || p >= ys.length) return false;
      if (track.xs[p] != null) { if (track.xs[p] < wide) count.left++; if (track.xs[p] > track.width - wide) count.right++; }
      return true;
    };
    for (let p = position; look(p); p--);
    for (let p = position + 1; look(p); p++);
    const other = track.side === 'right' ? 'left' : 'right';
    if (count[other] + 1 < count[track.side]) track.side = other;
    return track.side;
  }

  function select(index) {
    selected = index;
    if (!data || !frame.ready || !tracks.length) return;
    const {rows, order} = data, row = rows[index], position = data.position[index];
    curves.forEach((curve, j) => {
      const track = tracks[j], value = row[curve.key], on = present(value);
      dots[j].hidden = !on;
      if (on) dots[j].style.left = `${track.x(value)}px`;
      const text = on ? fmt(value) : 'No reading', wide = (text.length + (on ? curve.unit.length + 1 : 0)) * 6.7 + 14;
      readings[j].innerHTML = on ? `<b>${text}</b> ${curve.unit}` : text;
      const left = place(track, position, wide) === 'right';
      readings[j].style.left = `${track.left + (left ? track.width : 0)}px`;
      readings[j].classList.toggle('from-right', left);
    });
    frame.mark(row.depth_m, position, order.length, data.describe(index));
  }
  return {
    load(next) { data = next; selected = next.selected; frame.layout(); },
    layout: frame.layout, select,
    get lineY() { return frame.lineY; },
  };
}

/** Heat map of every spectrum by depth, above the selected spectrum on the same channel axis. */
export function createSpectra(root, handlers) {
  const canvas = root.querySelector('#heatmap'), gaps = root.querySelector('.gaps'), axis = root.querySelector('.channel-axis');
  const reading = root.querySelector('.reading'), empty = root.querySelector('.spectra-empty'), profile = root.querySelector('#single-spectrum'), counts = root.querySelector('.profile-scale');
  let data = null, selected = 0, peak = 1, stale = true;
  const frame = depthFrame(root.querySelector('.depth-frame'), {...handlers, draw});

  function draw(W, H) {
    if (!data) return;
    const {rows, order, spectra, raw} = data, bins = spectra.find(Boolean)?.length;
    frame.setScale(depthDomain(raw, rows), H, order.filter(i => data.flagged(rows[i])).map(i => rows[i].depth_m));
    empty.hidden = Boolean(bins);
    root.classList.toggle('no-spectra', !bins);
    if (bins) {
      const ratio = Math.min(2, devicePixelRatio || 1), tall = Math.round(H * ratio), y = depth => Math.round(frame.y(depth) * ratio);
      const cells = document.createElement('canvas');
      cells.width = bins; cells.height = tall;
      const pen = cells.getContext('2d'), image = pen.createImageData(bins, tall), top = Math.log1p(peak);
      const pixels = new Uint32Array(image.data.buffer);
      const colors = Array.from({length: 256}, (_, i) => { const [r, g, b] = heatColor(i / 255); return (255 << 24 | b << 16 | g << 8 | r) >>> 0; });
      order.forEach((index, p) => {
        const values = spectra[index];
        if (!values) return;
        const [from, to] = reach(order, rows, p), first = Math.max(0, y(from)), last = Math.min(tall, Math.max(first + 1, y(to)));
        for (let j = 0; j < bins; j++) {
          const color = colors[Math.round(Math.log1p(values[j]) / top * 255)];
          for (let row = first; row < last; row++) pixels[row * bins + j] = color;
        }
      });
      pen.putImageData(image, 0, 0);
      canvas.width = Math.round(W * ratio); canvas.height = tall;
      const screen = canvas.getContext('2d');
      screen.imageSmoothingEnabled = false;
      screen.drawImage(cells, 0, 0, canvas.width, tall);
      gaps.innerHTML = hatch(gapRuns(order, rows.map((r, i) => ({depth_m: r.depth_m, value: spectra[i] ? 1 : null})), 'value'), frame.y, 0, W, data.kind === 'spectra' ? 'No raw spectrum' : 'No spectrum');
      axis.innerHTML = [0, .25, .5, .75, 1].map(part => { const bin = Math.min(bins - 1, Math.round(part * bins)); return `<span style="left:${(bin + .5) / bins * 100}%">${bin}</span>`; }).join('');
    } else { gaps.innerHTML = axis.innerHTML = ''; }
    stale = false;
    select(selected);
  }

  function select(index) {
    selected = index;
    if (!data || stale || !frame.ready) return;
    const {rows, order, spectra, kind} = data, values = spectra[index], raw = kind === 'spectra', sample = rows[index].sample;
    const total = values?.reduce((a, b) => a + b, 0), most = values ? Math.max(...values) : 0, at = values?.indexOf(most);
    const amount = value => raw ? `${fmt(value, 0)} counts` : `${fmt(value)} cps`;
    reading.innerHTML = `#${sample} <b>${values ? amount(total) : 'No spectrum'}</b>`;
    frame.mark(rows[index].depth_m, data.position[index], order.length, data.describe(index));
    const W = 1000, H = 100, top = peak * 1.04, x = values ? (at + .5) / values.length * 100 : 0, up = most / top * 100;
    const mark = tickStep(top, profile.clientHeight || H, 34), marks = Array.from({length: Math.floor(top / mark) + 1}, (_, i) => i * mark);
    counts.innerHTML = values ? marks.map(v => `<span style="bottom:${v / top * 100}%">${fmt(v, Math.max(0, -Math.floor(Math.log10(mark))))}</span>`).join('') : '';
    profile.innerHTML = values
      ? `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Spectrum of sample ${sample}. ${amount(total)} in total. Tallest ${raw ? 'channel' : 'bin'}: ${at}."><path class="grid" d="${marks.map(v => `M0 ${H - v / top * H}H${W}`).join('')}"/><path class="area" d="${spectrumPath(values, top, W, H)}V${H}H0Z"/><path class="curve" d="${spectrumPath(values, top, W, H)}"/></svg>
        ${most ? `<span class="tallest" style="left:${x}%;bottom:${up}%">${amount(most)}, ${raw ? 'channel' : 'bin'} ${at}</span>` : ''}`
      : spectra.some(Boolean) ? `<p class="no-packet">No ${raw ? 'raw spectrum' : 'stabilized spectrum'} recorded for sample #${sample}. This is a gap, not a zero count.</p>` : '';
  }
  return {
    load(next) { data = next; selected = next.selected; peak = spectrumPeak(next.spectra) || 1; stale = true; frame.layout(); },
    layout: frame.layout, select,
    get lineY() { return frame.lineY; },
  };
}
