// Raw S5 packets drawn as a waterfall: channel across, measured depth down, counts up.
// Every profile uses one count scale. The background is drawn once per resize and
// only the selected profile is redrawn while a depth is being chosen.
export const CHANNELS = 512;
const CONTEXT_STEP = 7;  // reference profiles; the selected profile always shows every channel
const DEPTH_TOLERANCE = 1e-4;  // metres, the same tolerance as an attached spectrum CSV
const GROUND = '#101315';
const ACCENT = '#ff7842';
const DEPTH_TICKS = [0, 5, 10, 15, 20];
const FONT = 'Geist, "Helvetica Neue", Arial, sans-serif';

// Rows are sorted by depth. Positions beyond either end select the first or last record.
export function nearestRow(rows, depth) {
  let best = 0;
  for (let i = 1; i < rows.length; i++) {
    if (Math.abs(rows[i].depth_m - depth) < Math.abs(rows[best].depth_m - depth)) best = i;
  }
  return best;
}

// Join packets to the preview by sample ID. A packet from another depth, a short packet or a
// missing entry stops the view. A null packet is valid: nothing was recorded.
export function joinSpectra(rows, packets) {
  const byId = new Map(Array.isArray(packets) ? packets.map(packet => [packet?.sample, packet]) : []);
  if (byId.size !== rows.length) throw new Error('The raw packets do not match the S5 samples.');
  const joined = new Map();
  for (const row of rows) {
    const packet = byId.get(row.sample);
    if (!packet || !(Math.abs(packet.depth_m - row.depth_m) <= DEPTH_TOLERANCE)) {
      throw new Error(`The raw packet for sample ${row.sample} does not match its depth.`);
    }
    const counts = packet.spectrum;
    const complete = Array.isArray(counts) && counts.length === CHANNELS && counts.every(n => Number.isInteger(n) && n >= 0);
    if (counts !== null && !complete) throw new Error(`The raw packet for sample ${row.sample} is not readable.`);
    joined.set(row.sample, counts);
  }
  return joined;
}

export function createWaterfall(host, rows) {
  const [back, front] = host.querySelectorAll('canvas');
  const deepest = rows[rows.length - 1].depth_m;
  let spectra = null, box = null, pen = null;

  const y = depth => box.top + (box.bottom - box.top) * depth / deepest;
  // Shallow rows sit further away, so their channel axis is drawn narrower.
  const start = depth => box.left + box.inset * (1 - depth / deepest);
  const end = depth => box.right - box.inset * .42 * (1 - depth / deepest);
  const x = (channel, depth) => start(depth) + (end(depth) - start(depth)) * channel / (CHANNELS - 1);

  function prepare(canvas) {
    const ratio = Math.min(window.devicePixelRatio || 1, 3);
    canvas.width = Math.round(box.width * ratio);
    canvas.height = Math.round(box.height * ratio);
    const ctx = canvas.getContext('2d');
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.lineJoin = 'round';
    return ctx;
  }

  function trace(ctx, counts, depth) {
    const base = y(depth);
    ctx.beginPath();
    for (let i = 0; i < CHANNELS; i++) ctx.lineTo(x(i, depth), base - counts[i] * box.scale);
  }

  function measure() {
    const width = host.clientWidth, height = host.clientHeight;
    if (!width || !height) return false;
    const narrow = width < 440;
    box = {width, height, left: narrow ? 45 : 50, right: width - (narrow ? 43 : 52), bottom: height - 40, scale: 0};
    box.top = Math.max(24, height * .1);
    box.inset = (box.right - box.left) * .14;
    if (spectra) {
      // One scale for every row, small enough that no peak can leave the plot.
      let tallest = 1, fit = Infinity;
      for (const row of rows) {
        const counts = spectra.get(row.sample);
        if (!counts) continue;
        const peak = Math.max(...counts);
        tallest = Math.max(tallest, peak);
        if (peak) fit = Math.min(fit, (y(row.depth_m) - 18) / peak);
      }
      box.scale = Math.min(fit, (box.bottom - box.top) * .56 / tallest);
    }
    return true;
  }

  function drawBackground() {
    const ctx = prepare(back);
    ctx.font = `11px ${FONT}`;
    ctx.lineWidth = 1;
    ctx.strokeStyle = '#ffffff17';
    for (const channel of [0, 128, 256, 384, CHANNELS - 1]) {
      ctx.beginPath();
      ctx.moveTo(x(channel, 0), y(0));
      ctx.lineTo(x(channel, deepest), y(deepest) + 5);
      ctx.stroke();
      ctx.fillStyle = '#b9bdbd';
      ctx.textAlign = 'center';
      ctx.fillText(channel, x(channel, deepest), box.bottom + 18);
    }
    ctx.fillText('Raw channel', (box.left + box.right) / 2, box.bottom + 34);
    ctx.textAlign = 'right';
    for (const depth of [...DEPTH_TICKS, deepest]) {
      const line = Math.round(y(depth)) + .5;
      ctx.beginPath();
      ctx.moveTo(box.left - 6, line);
      ctx.lineTo(end(depth), line);
      ctx.stroke();
      ctx.fillText(depth === deepest ? depth.toFixed(2) : depth, box.left - 11, line + 4);
    }
    ctx.textAlign = 'left';
    ctx.fillText('Depth (m)', 0, Math.max(11, box.top - 14));
    if (!spectra) return;
    const pale = ctx.createLinearGradient(box.left, 0, box.right, 0);
    [[0, .85], [.3, .6], [.6, .34], [1, .28]].forEach(([at, alpha]) => pale.addColorStop(at, `rgba(206,214,211,${alpha})`));
    rows.forEach((row, index) => {
      const counts = spectra.get(row.sample);
      if (index % CONTEXT_STEP || !counts) return;  // a missing packet is left empty
      // Fill first, so nearer rows hide the ones behind them. Then stroke the profile alone.
      trace(ctx, counts, row.depth_m);
      ctx.lineTo(end(row.depth_m), y(row.depth_m));
      ctx.lineTo(start(row.depth_m), y(row.depth_m));
      ctx.fillStyle = GROUND;
      ctx.fill();
      trace(ctx, counts, row.depth_m);
      ctx.strokeStyle = pale;
      ctx.lineWidth = .8;
      ctx.globalAlpha = .55 + .35 * row.depth_m / deepest;
      ctx.stroke();
      ctx.globalAlpha = 1;
    });
    const bar = box.right + 13, size = 50 * box.scale;
    ctx.strokeStyle = '#b9bdbd';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(bar - 3, box.bottom - size); ctx.lineTo(bar + 3, box.bottom - size);
    ctx.moveTo(bar, box.bottom - size); ctx.lineTo(bar, box.bottom);
    ctx.moveTo(bar - 3, box.bottom); ctx.lineTo(bar + 3, box.bottom);
    ctx.stroke();
    ctx.fillStyle = '#b9bdbd';
    ctx.textAlign = 'center';
    ctx.fillText('50', bar + 6, box.bottom - size - 20);
    ctx.fillText('counts', bar + 6, box.bottom - size - 7);
  }

  function outlined(ctx, text, left, baseline) {
    ctx.lineWidth = 4;
    ctx.strokeStyle = GROUND;
    ctx.strokeText(text, left, baseline);
    ctx.fillText(text, left, baseline);
  }

  function drawSelection(index) {
    const row = rows[index], depth = row.depth_m, line = y(depth), ctx = pen;
    ctx.clearRect(0, 0, box.width, box.height);
    const counts = spectra?.get(row.sample);
    ctx.fillStyle = GROUND;
    for (const tick of [...DEPTH_TICKS, deepest]) {  // the selected depth replaces a tick it would touch
      if (Math.abs(y(tick) - line) < 18) ctx.fillRect(0, y(tick) - 8, box.left - 7, 16);
    }
    ctx.fillStyle = ACCENT;
    ctx.globalAlpha = .75;
    ctx.fillRect(box.left - 6, Math.round(line), end(depth) - box.left + 6, 1);
    ctx.globalAlpha = 1;
    if (counts) {
      const peak = counts.indexOf(Math.max(...counts)), summit = line - counts[peak] * box.scale;
      trace(ctx, counts, depth);
      ctx.strokeStyle = GROUND;
      ctx.lineWidth = 5;
      ctx.stroke();
      const glow = ctx.createLinearGradient(0, summit, 0, line);
      glow.addColorStop(0, '#ff784259');
      glow.addColorStop(1, '#ff784205');
      ctx.lineTo(end(depth), line);
      ctx.lineTo(start(depth), line);
      ctx.fillStyle = glow;
      ctx.fill();
      trace(ctx, counts, depth);
      ctx.strokeStyle = ACCENT;
      ctx.lineWidth = 1.6;
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(x(peak, depth), summit, 3, 0, 7);
      ctx.fillStyle = '#fff';
      ctx.fill();
      ctx.font = `500 12px ${FONT}`;
      ctx.textAlign = 'left';
      outlined(ctx, `${counts[peak]} counts, channel ${peak}`, x(peak, depth) + 12, summit + 4);
    } else if (counts === null) {
      // Leave an open slot. A flat line here would read as a recorded zero.
      const height = 26, left = start(depth), right = end(depth);
      ctx.fillStyle = GROUND;
      ctx.globalAlpha = .86;
      ctx.fillRect(left, line - height, right - left, height);
      ctx.globalAlpha = 1;
      ctx.strokeStyle = ACCENT;
      ctx.lineWidth = 1;
      ctx.setLineDash([3, 4]);
      ctx.strokeRect(left + .5, Math.round(line - height) + .5, right - left - 1, height);
      ctx.setLineDash([]);
      ctx.font = `500 13px ${FONT}`;
      ctx.textAlign = 'center';
      ctx.fillStyle = '#ffa27b';
      ctx.fillText('No raw packet recorded', (left + right) / 2, line - height / 2 + 4.5);
    }
    ctx.fillStyle = ACCENT;
    ctx.beginPath();
    ctx.roundRect(0, line - 10, box.left - 6, 20, 3);
    ctx.fill();
    ctx.fillStyle = '#160e0a';
    ctx.font = `600 12px ${FONT}`;
    ctx.textAlign = 'center';
    ctx.fillText(depth.toFixed(2), (box.left - 6) / 2, line + 4.5);
  }

  return {
    get ready() { return Boolean(spectra); },
    load(joined) { spectra = joined; },
    // Returns false while the plot has no size, for example after leaving this screen.
    resize() {
      if (!measure()) return false;
      drawBackground();
      pen = prepare(front);
      return true;
    },
    select: drawSelection,
    guide: index => Math.round(y(rows[index].depth_m)),
    depthAt: offset => (offset - box.top) / (box.bottom - box.top) * deepest,
  };
}
