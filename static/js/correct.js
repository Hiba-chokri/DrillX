// Correct: one decision at a time. The original, the evidence, the choice and the number that
// would be saved sit together. Nothing here writes to the saved run; Apply does, in app.js.
import {fmt, present, readingCell} from './log-view.js';
const $ = selector => document.querySelector(selector);

export const CURVE_KEYS = ['GR_API', 'K_pct', 'U_ppm', 'Th_ppm'];
export const cellKey = (sample, field) => `${sample}|${field}`;
/** A number as it is saved: up to eight decimals, without padding. */
export const exact = value => present(value) ? value.toLocaleString('en-US', {maximumFractionDigits: 8}) : 'No reading';
export const median = values => {
  const sorted = [...values].sort((a, b) => a - b), half = sorted.length >> 1;
  return sorted.length % 2 ? sorted[half] : (sorted[half - 1] + sorted[half]) / 2;
};
/** Field keys of the file as words, for the labels and explanations of the checks. */
export const plain = text => Object.entries({GR_API: 'gamma ray', K_pct: 'potassium', U_ppm: 'uranium', Th_ppm: 'thorium', live_s: 'live time', dead_s: 'dead time', _err: ' uncertainty'})
  .reduce((line, [key, word]) => line.replaceAll(key, word), String(text ?? '')).replace(/^\p{Ll}/u, letter => letter.toUpperCase());
/** The readings around one position, three on each side, as the spike check sees them. */
export const around = (order, at, half=3) => order.slice(Math.max(0, at - half), at + half + 1);
/** Local median and the distance from it that the spike check accepts. */
export function localCheck(values) {
  const known = values.filter(present);
  if (known.length < 3) return null;
  const middle = median(known), mad = median(known.map(value => Math.abs(value - middle)));
  return {median: middle, mad, limit: 3 * 1.4826 * mad, readings: known.length};
}
/** Gamma ray worked out from the detector packet, or the reason it cannot be. */
export function fromCounts(row, factor) {
  if (!present(row.counts) || !present(row.live_s)) return {value: null, why: 'no packet'};
  if (row.live_s <= 0 || row.counts < 0 || !Number.isInteger(row.counts)) return {value: null, why: 'unusable packet'};
  if (!factor) return {value: null, why: 'no factor'};
  const value = row.counts / row.live_s * factor;
  return {value, tolerance: Math.max(.05, .005 * Math.abs(value))};
}
/** What a validation issue shows: the recorded field to read, and whether a curve can be edited. */
export function issueTarget(issue) {
  const recorded = {packet: 'counts', raw_spectrum: 'counts'}[issue.field] || issue.field;
  const sequence = ['repeated_depth', 'direction_change', 'time_not_increasing', 'invalid_timestamp', 'missing_timestamp'].includes(issue.code);
  return {recorded, editable: CURVE_KEYS.includes(issue.field) && issue.index != null, sequence};
}
/** Decisions in the draft that the saved revision does not have yet, and saved ones the draft drops. */
export function draftChanges(draft, saved) {
  const list = [];
  for (const [kind, same] of [['edits', (a, b) => a.value === b.value && a.reason === b.reason], ['approvals', (a, b) => a.value === b.value]]) {
    const before = new Map(saved[kind].map(item => [cellKey(item.sample, item.field), item]));
    const now = new Map(draft[kind].map(item => [cellKey(item.sample, item.field), item]));
    for (const [key, item] of now) if (!before.has(key) || !same(item, before.get(key))) list.push({...item, kind, change: before.has(key) ? 'changed' : 'added'});
    for (const [key, item] of before) if (!now.has(key)) list.push({...item, kind, change: 'removed'});
  }
  return list;
}
/** The draft with one cell decided again. A cell has one decision: an edit, a replacement, or neither. */
export function decide(draft, sample, field, decision) {
  const others = list => list.filter(item => item.sample !== sample || item.field !== field);
  const edits = others(draft.edits), approvals = others(draft.approvals);
  if (decision.choice === 'manual') edits.push({sample, field, value: decision.value, reason: decision.reason});
  if (decision.choice === 'median') approvals.push({sample, field, value: decision.value});
  return {edits, approvals};
}

export function createCorrect({state, curves, api, esc, toast, settings, settingChanges, changed, formReady}) {
  const curveOf = field => curves.find(curve => curve.key === field);
  const focus = {field: 'GR_API', issue: null, queue: 'warnings', place: -1, index: -1};
  const notes = new Map();  // typed but not added yet, per cell
  let run = 0, forecastRun = 0, timer, forecastTimer, outcome = null, loaded = false, failed = '';

  const rows = () => state.data.raw;
  const draft = () => ({edits: state.edits, approvals: state.approvals});
  const saved = () => ({edits: state.data.edits, approvals: state.data.approvals || []});
  const issues = () => state.data.issues || [];
  const issue = () => focus.issue == null ? null : issues()[focus.issue];
  const sampleNow = () => rows()[state.selected].sample;
  const suggestionFor = (sample, field) => state.suggestions.find(s => s.sample === sample && s.field === field);
  const inDraft = (list, sample, field) => list.find(item => item.sample === sample && item.field === field);
  const unit = field => curveOf(field)?.unit || {depth_m: 'm', speed_m_min: 'm/min', live_s: 's', dead_s: 's', counts: 'counts', voltage_V: 'V', current_mA: 'mA'}[field] || '';
  const name = field => curveOf(field)?.name || {chi2: 'Chi²', speed_m_min: 'Logging speed', depth_m: 'Depth', timestamp: 'Time', packet: 'Detector packet', raw_spectrum: 'Raw spectrum total', counts: 'Detector counts', live_s: 'Live time', dead_s: 'Dead time', K_pct_err: 'Potassium uncertainty', U_ppm_err: 'Uranium uncertainty', Th_ppm_err: 'Thorium uncertainty', voltage_V: 'Voltage', current_mA: 'Current'}[field] || field;
  const neighbour = (index, field) => (index === state.selected ? null : inDraft(state.edits, rows()[index].sample, field)?.value) ?? rows()[index][field];
  const changes = () => draftChanges(draft(), saved());

  function status(sample, field) {
    if (notes.has(cellKey(sample, field))) return ['typing', 'Not added yet'];
    const pending = changes().find(item => item.sample === sample && item.field === field && item.change !== 'removed')
      || changes().find(item => item.sample === sample && item.field === field);
    if (pending) return ['pending', pending.change === 'removed' ? 'Pending: original' : `Pending: ${fmt(pending.value)}`];
    const edit = inDraft(state.edits, sample, field), approval = inDraft(state.approvals, sample, field);
    if (edit) return ['applied', `Corrected: ${fmt(edit.value)}`];
    if (approval) return ['applied', `Replaced: ${fmt(approval.value)}`];
    return ['kept', 'Original kept'];
  }

  // The list on the left: original warnings, or spike suggestions.
  const suggestionOrder = () => state.suggestions.slice().sort((a, b) => b.eligible - a.eligible || state.position[a.index] - state.position[b.index] || CURVE_KEYS.indexOf(a.field) - CURVE_KEYS.indexOf(b.field));
  function entries() {
    if (focus.queue === 'warnings') return issues().map((item, at) => ({at, index: item.index, sample: item.sample, field: item.field, depth: item.depth_m, title: plain(item.label), editable: issueTarget(item).editable}));
    return suggestionOrder().map(item => ({at: null, index: item.index, sample: item.sample, field: item.field, depth: item.depth_m, title: `${curveOf(item.field).name} ${fmt(item.original)}, near ${fmt(item.suggested)}`, editable: true, reviewOnly: !item.eligible}));
  }
  const isCurrent = entry => focus.queue === 'warnings' ? entry.at === focus.issue : entry.index === state.selected && entry.field === focus.field;
  function renderQueue() {
    const list = entries(), at = list.findIndex(isCurrent);
    $('#warning-count').textContent = issues().length;
    $('#spike-count').textContent = loaded ? state.suggestions.length : '…';
    document.querySelectorAll('[data-queue]').forEach(el => el.setAttribute('aria-pressed', String(el.dataset.queue === focus.queue)));
    const replaceable = state.suggestions.filter(s => s.eligible).length;
    $('#queue-note').textContent = focus.queue === 'warnings' ? 'Found in the original file. A correction never removes a warning.'
      : failed ? failed : !loaded ? 'Comparing each reading with its neighbours…'
      : `Readings far from their neighbours. ${replaceable} can be replaced, ${state.suggestions.length - replaceable} are for review only. Nothing is replaced until you choose it.`;
    $('#queue-list').innerHTML = list.map((entry, i) => {
      const [kind, text] = entry.editable ? status(entry.sample, entry.field) : ['review', 'Review only'];
      const label = entry.reviewOnly && kind === 'kept' ? ['review', 'Review only'] : [kind, text];
      return `<li><button type="button" data-entry="${i}"${i === at ? ' aria-current="true"' : ''}><span class="entry-depth">${entry.depth == null ? 'Whole run' : `${fmt(entry.depth)} m`}</span><strong>${esc(entry.title)}</strong><small>${entry.sample == null ? '' : `#${entry.sample}`}${focus.queue === 'warnings' ? `${entry.sample == null ? '' : ' · '}${esc(name(entry.field))}` : ''}</small><em class="${label[0]}">${esc(label[1])}</em></button></li>`;
    }).join('') || `<li class="queue-empty">${focus.queue === 'warnings' ? 'No warnings in this file.' : loaded ? 'No reading is far from its neighbours.' : ''}</li>`;
    if (at >= 0) focus.place = at;
    $('#queue-place').textContent = at < 0 ? `${list.length} in the list` : `${at + 1} of ${list.length}`;
    $('#queue-previous').disabled = !list[(at < 0 ? focus.place : at) - 1];
    $('#queue-next').disabled = !list[(at < 0 ? focus.place : at) + 1];
    $('#queue-list [aria-current]')?.scrollIntoView({block: 'nearest'});
  }
  function step(by) {
    const list = entries(), at = list.findIndex(isCurrent), next = list[(at < 0 ? focus.place : at) + by];
    if (next) open(next);
  }
  function open(entry) {
    focus.issue = entry.at ?? issueAt(entry.index, entry.field);
    focus.field = entry.field;
    if (entry.index != null) state.selected = entry.index;
    closeList();
    render(true);
  }
  const issueAt = (index, field) => { const at = issues().findIndex(item => item.index === index && item.field === field); return at < 0 ? null : at; };
  function closeList() {
    $('#queue').classList.remove('listing');
    $('#queue-toggle').setAttribute('aria-expanded', 'false');
  }

  // One reading: original, evidence, neighbours.
  function nearbyTable(field, sequence, estimates) {
    const order = sequence ? rows().map((_, i) => i) : state.sorted, at = order.indexOf(state.selected), near = around(order, at);
    const text = field === 'timestamp', value = index => rows()[index][field];
    const shown = text ? [] : [...near.map(value), ...estimates.map(e => e.value)].filter(present);
    const low = Math.min(...shown), span = Math.max(...shown) - low, place = v => span ? 4 + (v - low) / span * 92 : 50;
    const lines = estimates.filter(e => present(e.value)).map(e => `<u class="${e.mark}" style="left:${place(e.value).toFixed(2)}%"></u>`).join('');
    const digits = field === 'depth_m' ? 4 : field === 'counts' ? 0 : 2, color = curveOf(field)?.color || '#4d545b';
    return `<table class="nearby" style="--curve:${color}"><caption>${sequence ? 'In the order they were recorded' : 'Readings just above and below'}</caption>
      <thead><tr><th scope="col">Sample</th><th scope="col">Depth <small>m</small></th><th scope="col" aria-hidden="true"></th><th scope="col">${esc(name(field))}${unit(field) && field !== 'counts' ? ` <small>${esc(unit(field))}</small>` : ''}</th></tr></thead>
      <tbody>${near.map(index => {
        const row = rows()[index], v = value(index), edited = inDraft(state.edits, row.sample, field);
        return `<tr${index === state.selected ? ' class="this" aria-current="true"' : ''}><td>#${row.sample}</td><td>${fmt(row.depth_m)}</td><td aria-hidden="true"><span class="strip">${lines}${present(v) ? `<i style="left:${place(v).toFixed(2)}%"></i>` : text ? '' : '<span class="gap"></span>'}</span></td><td>${text ? esc(v || 'No time') : readingCell(v, digits)}${edited && index !== state.selected ? ` <small>now ${fmt(edited.value)}</small>` : ''}</td></tr>`;
      }).join('')}</tbody></table>`;
  }
  function estimatesFor(field) {
    const row = rows()[state.selected], list = [];
    if (field === 'GR_API') {
      const factor = state.data.metadata.calibration?.GR_factor, counted = fromCounts(row, factor);
      list.push({mark: 'counted', title: 'From the detector counts', value: counted.value, text: counted.value != null
        ? `${fmt(row.counts, 0)} counts ÷ ${exact(row.live_s)} s × ${factor} API per cps. Recorded at this depth.`
        : {'no packet': 'No detector counts were recorded at this depth.', 'unusable packet': 'The counts or the live time at this depth cannot be used.', 'no factor': 'The run has no GR factor, so the counts cannot be turned into API.'}[counted.why],
        factor: counted.why === 'no factor', away: counted.value != null && present(row[field]) ? `${fmt(Math.abs(row[field] - counted.value))} API from the original. ${fmt(counted.tolerance)} is allowed.` : ''});
    }
    const suggestion = suggestionFor(row.sample, field), near = around(state.sorted, state.position[state.selected]);
    const check = localCheck(near.map(index => neighbour(index, field))), middle = suggestion?.suggested ?? check?.median;
    const limit = suggestion ? 3 * 1.4826 * suggestion.local_mad : check?.limit;
    if (present(middle)) list.push({mark: 'middle', title: 'Local median', value: middle, text: `The middle of the ${check.readings} nearest readings, this one included. It describes the neighbours, not this depth.`,
      away: !present(row[field]) ? '' : `${fmt(Math.abs(row[field] - middle))} ${unit(field)} from the original.${limit ? ` Up to ${fmt(limit)} is usual here.` : ''}`});
    return list;
  }
  function render(arriving=false) {
    if (!state.data) return;
    if (focus.issue != null && (!issues()[focus.issue] || issues()[focus.issue].index != null && issues()[focus.issue].index !== state.selected)) focus.issue = null;
    const item = issue(), row = rows()[state.selected], whole = item && item.index == null;
    const target = item ? issueTarget(item) : {recorded: focus.field, editable: true, sequence: false};
    const field = target.recorded, editable = target.editable, suggestion = editable && suggestionFor(row.sample, focus.field);
    const processed = state.data.processed[state.selected], shift = state.data.options.depth_shift;
    $('#decision-title').textContent = item ? plain(item.label) : suggestion ? 'Far from its neighbours' : 'No warning on this reading';
    $('#decision-where').textContent = whole ? `${name(item.field)} · whole run` : `${name(item ? item.field : focus.field)}${focus.field === 'GR_API' && editable ? ' (candidate)' : ''} · sample #${row.sample} · ${fmt(row.depth_m)} m${shift ? `, ${fmt(processed.depth_m)} m after the depth shift` : ''}`;
    $('#decision-fields').hidden = Boolean(whole);
    $('#decision-fields').innerHTML = `<span>${editable ? 'Curve' : 'Curves at this depth'}</span>${curves.map(c => `<button type="button" data-curve="${c.key}" aria-pressed="${editable && c.key === focus.field}" title="${esc(c.name)}"><i class="curve-dot" style="background:${c.color}"></i>${c.short}</button>`).join('')}`;
    const recorded = whole ? null : row[field], estimates = editable ? estimatesFor(focus.field) : [];
    const now = editable ? processed[focus.field] : recorded;
    $('#decision-original').innerHTML = whole ? '' : `<div><span>Original${field === 'counts' && item?.field === 'packet' ? ' counts' : ''}</span><strong${recorded == null || recorded === '' ? ' class="none"' : ''}>${present(recorded) ? `${fmt(recorded, field === 'counts' ? 0 : 2)} <small>${esc(unit(field))}</small>` : recorded ? esc(recorded) : 'No reading'}</strong>${present(recorded) && exact(recorded) !== fmt(recorded) && field !== 'counts' ? `<small>${exact(recorded)} in the file</small>` : ''}</div>`
      + (editable && now !== recorded ? `<div class="now"><span>Revision ${state.data.history.length}</span><strong${present(now) ? '' : ' class="none"'}>${present(now) ? `${fmt(now)} <small>${esc(unit(field))}</small>` : 'No reading'}</strong><small>The original stays in the file.</small></div>` : '');
    const reason = item ? plain(item.explanation) : suggestion ? `${fmt(suggestion.original)} ${unit(focus.field)} is ${fmt(Math.abs(suggestion.original - suggestion.suggested))} from the middle of its neighbours. ${suggestion.eligible ? 'A high reading can also be real.' : 'Most neighbours share one value, so the usual spread is unknown and the difference cannot be judged.'}` : editable ? 'The original checks found nothing wrong here.' : '';
    $('#decision-evidence').innerHTML = `<p>${esc(reason)}</p>${estimates.length ? `<dl class="estimates">${estimates.map(e => `<div class="${e.mark}"><dt>${e.title}</dt><dd><b${present(e.value) ? '' : ' class="none"'}>${present(e.value) ? `${fmt(e.value)} <small>${esc(unit(focus.field))}</small>` : 'Not available'}</b><span>${e.text}${e.away ? ` ${e.away}` : ''}${e.factor ? ' <button type="button" class="text-button" data-factor>Enter the GR factor</button>' : ''}</span></dd></div>`).join('')}</dl>` : ''}`;
    $('#decision-nearby').innerHTML = whole ? '' : nearbyTable(field, target.sequence, estimates);
    renderChoice(item, editable, suggestion, estimates);
    renderQueue();
    if (arriving) {
      const card = $('#decision'), top = card.getBoundingClientRect().top;
      if (top < 0 || top > innerHeight * .6) card.scrollIntoView({block: 'start'});
    }
  }

  // The decision and the number it would save.
  const cell = () => cellKey(sampleNow(), focus.field);
  const added = () => {
    const edit = inDraft(state.edits, sampleNow(), focus.field), approval = inDraft(state.approvals, sampleNow(), focus.field);
    return edit ? {choice: 'manual', value: String(edit.value), reason: edit.reason} : {choice: approval ? 'median' : 'keep', value: '', reason: ''};
  };
  const typed = () => ({choice: $('#decision-form').elements.decision.value, value: $('#manual-value').value.trim(), reason: $('#manual-reason').value});
  const settled = (a, b) => a.choice === b.choice && (a.choice !== 'manual' || Number(a.value) === Number(b.value) && a.reason.trim() === b.reason.trim());
  function renderChoice(item, editable, suggestion, estimates) {
    const form = $('#decision-form'), field = focus.field, original = rows()[state.selected][field], u = unit(field);
    form.hidden = !editable;
    $('#review-only').hidden = editable;
    $('#decision-error').textContent = '';
    if (!editable) {
      $('#review-only').innerHTML = `<h3>For review only</h3><p>${esc(item.action)}</p><p>${item.index == null ? 'Nothing can be corrected for a missing column.' : 'DrillX cannot edit this field. Compare it with the acquisition record, or choose a curve above to check the readings at this depth.'}</p>`;
      return;
    }
    $('#proposed').textContent = item ? item.action : suggestion ? suggestion.action : 'Nothing is proposed for this reading.';
    $('#keep-value').textContent = present(original) ? `${fmt(original)} ${u}` : 'Gap';
    $('#keep-note').textContent = present(original) ? 'The reading stays as recorded.' : 'A gap stays a gap. Nothing is filled in.';
    const choice = $('#choose-median');
    choice.disabled = !suggestion?.eligible;
    $('#median-value').textContent = suggestion ? `${fmt(suggestion.suggested)} ${u}` : '';
    $('#median-note').textContent = suggestion?.eligible ? 'An estimate from the neighbours.' : suggestion ? `Not allowed: ${suggestion.local_mad === 0 ? 'most neighbours share one value' : 'it would turn a positive reading into zero'}.`
      : !present(original) ? 'Not available: filters never fill a gap.' : inDraft(state.edits, sampleNow(), field) ? 'Keep the original first. This reading has a value entered by hand.' : loaded ? 'Not available: the reading is close to its neighbours.' : failed || 'Checking the neighbours…';
    $('#manual-unit').textContent = u;
    const counted = estimates.find(e => e.mark === 'counted')?.value;
    $('#use-counts').hidden = !present(counted);
    if (present(counted)) { $('#use-counts').dataset.value = String(Number(counted.toFixed(8))); $('#use-counts').textContent = `Fill in ${exact(counted)} from the counts`; }
    const shown = notes.get(cell()) || added();
    form.elements.decision.value = choice.disabled && shown.choice === 'median' ? 'keep' : shown.choice;
    $('#manual-value').value = shown.value;
    $('#manual-reason').value = shown.reason;
    renderForecast();
  }
  function setSaved(value, note, waiting=false) {
    $('#saved-value').textContent = value;
    $('#saved-note').textContent = note;
    $('#saved').classList.toggle('waiting', waiting);
  }
  /** Read the form, then ask the server what this decision would save with the current settings. */
  function renderForecast() {
    const now = typed(), same = settled(now, added()), field = focus.field, sample = sampleNow(), original = rows()[state.selected][field], u = unit(field);
    $('#manual-fields').hidden = now.choice !== 'manual';
    $('#decide-button').disabled = same;
    $('#decide-button').textContent = same ? changes().some(c => c.sample === sample && c.field === field) ? 'Added to pending' : now.choice === 'keep' ? 'Original kept' : 'Already applied'
      : now.choice === 'keep' ? 'Keep the original' : now.choice === 'median' ? 'Add this replacement' : 'Add this value';
    clearTimeout(forecastTimer);
    const at = ++forecastRun;
    if (now.choice === 'manual') {
      const value = Number(now.value);
      if (!now.value || !Number.isFinite(value)) return setSaved('—', 'Enter a value.');
      return setSaved(`${exact(value)} ${u}`, settings().smooth_m ? 'Exactly this number. Smoothing does not change it.' : 'Exactly this number.');
    }
    if (!formReady()) return setSaved('—', 'Fix the highlighted setting to see the saved value.');
    if (!settings().smooth_m || now.choice === 'keep' && !present(original)) {
      const value = now.choice === 'median' ? suggestionFor(sample, field)?.suggested : original;
      return setSaved(present(value) ? `${exact(value)} ${u}` : 'No reading', now.choice === 'median' ? 'The local median.' : present(original) ? 'Same as the original.' : 'Saved as a gap.');
    }
    setSaved($('#saved-value').textContent, 'Working out the smoothed value…', true);
    forecastTimer = setTimeout(async () => {
      try {
        const decision = {choice: now.choice, value: suggestionFor(sample, field)?.suggested}, result = await rehearse(decide(draft(), sample, field, decision));
        if (at !== forecastRun) return;
        const value = result.changes.find(c => c.sample === sample && c.field === field)?.value ?? original;
        setSaved(`${exact(value)} ${u}`, `${now.choice === 'keep' ? 'The original' : 'The local median'}, smoothed over ${fmt(settings().smooth_m)} m.`);
      } catch (error) { if (at === forecastRun) setSaved('—', `The saved value could not be worked out: ${error.message}`); }
    }, 180);
  }
  const rehearse = ({edits, approvals}) => api(`/api/datasets/${state.data.id}/preview`, {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({options: settings(), edits, approvals})});
  function remember() {
    const now = typed();
    if (settled(now, added())) notes.delete(cell()); else notes.set(cell(), now);
    $('#decision-error').textContent = '';
    renderForecast();
    renderQueue();
    renderLedger();
  }
  async function add(event) {
    event.preventDefault();
    const now = typed(), sample = sampleNow(), field = focus.field, value = Number(now.value), suggestion = suggestionFor(sample, field);
    const problem = now.choice !== 'manual' ? '' : !now.value || !Number.isFinite(value) || Math.abs(value) > 1e9 ? ['#manual-value', 'Enter a number.'] : !now.reason.trim() ? ['#manual-reason', 'Write why this value is better than the original.'] : '';
    if (problem) { $('#decision-error').textContent = problem[1]; $(problem[0]).focus(); return; }
    const next = decide(draft(), sample, field, {choice: now.choice, value: now.choice === 'median' ? suggestion.suggested : value, reason: now.reason.trim()});
    state.edits = next.edits; state.approvals = next.approvals;
    notes.delete(cell());
    changed({approved: now.choice === 'median'});
    render();
    const list = entries(), more = list.findIndex(isCurrent) < list.length - 1;
    toast(now.choice === 'keep' ? `The original reading of sample #${sample} is kept.` : `Added to pending. Apply corrections to save it.`);
    if (more) $('#queue-next').focus({preventScroll: true}); else $('#decision-title').focus({preventScroll: true});
  }

  /** Suggestions and results for the current draft. Runs after every change; the last one wins. */
  function refresh(wait=0) {
    clearTimeout(timer);
    const id = ++run;
    renderLedger();
    if (!formReady()) { if (state.step === 'correct') render(); return; }
    timer = setTimeout(async () => {
      try {
        const result = await rehearse(draft());
        if (id !== run) return;
        state.suggestions = result.suggestions; outcome = result.changes; loaded = true; failed = '';
        if (result.stale.length) {
          const gone = new Set(result.stale.map(item => cellKey(item.sample, item.field)));
          state.approvals = state.approvals.filter(item => !gone.has(cellKey(item.sample, item.field)));
          toast(`${result.stale.length === 1 ? 'A replacement was' : `${result.stale.length} replacements were`} removed from pending: ${result.stale.slice(0, 3).map(item => `#${item.sample} ${curveOf(item.field)?.short || ''}`).join(', ')}. The neighbours changed, so the suggested value is no longer the one you chose.`, true);
          changed({});
        }
      } catch (error) {
        if (id !== run) return;
        outcome = null; loaded = false; failed = `Suggestions could not be loaded: ${error.message}`;
      }
      if (state.step === 'correct') render();
      renderLedger();
    }, wait);
  }

  // Pending and applied are two separate lists.
  function line(item, undo) {
    const index = rows().findIndex(row => row.sample === item.sample), original = rows()[index][item.field], u = unit(item.field), gone = item.change === 'removed';
    const result = outcome?.find(c => c.sample === item.sample && c.field === item.field)?.value;
    return `<li><button type="button" class="ledger-open" data-index="${index}" data-field="${item.field}"><strong>#${item.sample} ${esc(name(item.field))}</strong><small>${fmt(rows()[index].depth_m)} m</small></button>
      <p class="ledger-values">${gone ? `${exact(item.value)} <span aria-hidden="true">→</span><span class="sr-only">back to</span> <b>${present(original) ? exact(original) : 'No reading'}</b>` : `${present(original) ? exact(original) : 'No reading'} <span aria-hidden="true">→</span><span class="sr-only">to</span> <b>${exact(item.value)}</b>`} ${esc(u)}</p>
      ${gone ? '<p>The original reading comes back.</p>' : item.kind === 'edits' ? `<p>${esc(item.reason)}</p>` : undo && present(result) && result !== item.value ? `<p>Saved as ${exact(result)} after smoothing.</p>` : ''}${undo ? `<button type="button" class="text-button" data-undo="${cellKey(item.sample, item.field)}">Undo</button>` : ''}</li>`;
  }
  const group = (title, items, undo) => items.length ? `<h3>${title} <span>${items.length}</span></h3><ul>${items.map(item => line(item, undo)).join('')}</ul>` : '';
  function renderLedger() {
    if (!state.data) return;
    const list = changes(), options = settingChanges(), total = list.length + options.length, data = state.data;
    $('#pending-count').textContent = total ? `${total} not saved` : 'None';
    $('#pending-count').className = `badge ${total ? 'amber' : 'neutral'}`;
    const smoothed = outcome?.filter(c => c.kind.endsWith('smoothing')).length;
    $('#pending-list').innerHTML = total ? group('Manual edits', list.filter(c => c.kind === 'edits'), true) + group('Spike replacements you chose', list.filter(c => c.kind === 'approvals'), true)
      + (options.length ? `<h3>Settings <span>${options.length}</span></h3><ul>${options.map(o => `<li><strong>${esc(o.name)}</strong><p class="ledger-values">${esc(o.from)} <span aria-hidden="true">→</span><span class="sr-only">to</span> <b>${esc(o.to)}</b></p></li>`).join('')}</ul>` : '')
      + (outcome && formReady() ? `<p class="ledger-sum">After applying, ${outcome.length === 1 ? '1 value differs' : `${fmt(outcome.length, 0)} values differ`} from the original${smoothed ? `, ${fmt(smoothed, 0)} of them through smoothing` : ''}.</p>` : '')
      : '<p>Nothing is waiting. A decision goes here first, and is saved only when you apply it.</p>';
    $('#pending-notes').textContent = notes.size ? `${notes.size === 1 ? 'One reading has' : `${notes.size} readings have`} a choice you have not added yet.` : '';
    $('#apply-draft').disabled = $('#discard-draft').disabled = !total;
    const kept = saved(), count = data.changes?.filter(c => c.kind.endsWith('smoothing')).length;
    $('#applied-revision').textContent = `Revision ${data.history.length}`;
    $('#applied-list').innerHTML = (group('Manual edits', kept.edits.map(item => ({...item, kind: 'edits'})), false) + group('Spike replacements you chose', kept.approvals.map(item => ({...item, kind: 'approvals'})), false)
      + (count ? `<h3>Smoothing <span>${fmt(count, 0)}</span></h3><p>${fmt(data.options.smooth_m)} m window. Manual edits and gaps are left alone.</p>` : '')
      + (data.options.depth_shift ? `<h3>Depth shift</h3><p>${fmt(data.options.depth_shift)} m on every reading.</p>` : '')) || '<p>Every value is the original reading.</p>';
    $('#applied-warnings').textContent = `${issues().length} original ${issues().length === 1 ? 'warning' : 'warnings'}. They describe the file and stay after a correction.`;
    $('#history-count').textContent = data.history.length;
    $('#history-list').innerHTML = data.history.map((entry, i) => {
      const parts = [[entry.edits?.length, 'manual edit'], [entry.approvals?.length, 'replacement']].filter(([n]) => n).map(([n, text]) => `${n} ${text}${n > 1 ? 's' : ''}`);
      if (entry.options?.smooth_m) parts.push(`${fmt(entry.options.smooth_m)} m smoothing`);
      if (entry.options?.depth_shift) parts.push(`${fmt(entry.options.depth_shift)} m depth shift`);
      const when = new Date(entry.at);
      return `<li><strong>Revision ${entry.revision ?? i + 1}</strong> <time datetime="${esc(entry.at)}">${Number.isNaN(when.getTime()) ? '' : when.toLocaleString('en-GB', {day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'})}</time><p>${parts.join(', ') || 'Original readings'}${entry.changes ? `. ${fmt(entry.changes, 0)} value${entry.changes > 1 ? 's' : ''} changed` : ''}.</p></li>`;
    }).reverse().join('');
    $('#reset-applied').disabled = !(kept.edits.length || kept.approvals.length || data.changes?.length || data.options.depth_shift);
  }
  function undo(key) {
    const [sample, field] = key.split('|'), old = saved(), same = item => String(item.sample) === sample && item.field === field;
    for (const kind of ['edits', 'approvals']) state[kind] = [...state[kind].filter(item => !same(item)), ...old[kind].filter(same).map(item => ({...item}))];
    notes.delete(key);
    changed({});
    render();
  }

  $('#queue').addEventListener('click', event => {
    const kind = event.target.closest('[data-queue]'), entry = event.target.closest('[data-entry]');
    if (kind) {
      focus.queue = kind.dataset.queue; focus.place = -1;
      const list = entries();
      if (list.length && !list.some(isCurrent)) { const near = list.find(item => item.index === state.selected) || list[0]; focus.issue = near.at ?? issueAt(near.index, near.field); focus.field = near.field; if (near.index != null) state.selected = near.index; }
      render();
    }
    if (entry) open(entries()[Number(entry.dataset.entry)]);
  });
  $('#queue-toggle').addEventListener('click', () => {
    const listing = $('#queue').classList.toggle('listing');
    $('#queue-toggle').setAttribute('aria-expanded', String(listing));
  });
  $('#queue-previous').addEventListener('click', () => step(-1));
  $('#queue-next').addEventListener('click', () => step(1));
  $('#decision-fields').addEventListener('click', event => {
    const button = event.target.closest('[data-curve]');
    if (!button) return;
    focus.field = button.dataset.curve; focus.issue = issueAt(state.selected, focus.field);
    render();
    $(`#decision-fields [data-curve="${focus.field}"]`).focus({preventScroll: true});
  });
  $('#decision-evidence').addEventListener('click', event => {
    if (!event.target.closest('[data-factor]')) return;
    $('.qc-settings').open = true;
    $('#gr-factor').scrollIntoView({block: 'center'});
    $('#gr-factor').focus({preventScroll: true});
  });
  $('#decision-form').addEventListener('input', remember);
  $('#decision-form').addEventListener('submit', add);
  $('#use-counts').addEventListener('click', () => { $('#manual-value').value = $('#use-counts').dataset.value; remember(); $('#manual-reason').focus(); });
  $('#pending-list').addEventListener('click', event => {
    const button = event.target.closest('[data-undo]');
    if (button) { undo(button.dataset.undo); $('#ledger-title').focus({preventScroll: true}); }
  });
  for (const list of ['#pending-list', '#applied-list']) $(list).addEventListener('click', event => {
    const button = event.target.closest('.ledger-open');
    if (button) { show(Number(button.dataset.index), button.dataset.field); $('#decision').scrollIntoView({block: 'start'}); $('#decision-title').focus({preventScroll: true}); }
  });

  /** Open one reading: a curve if given, else its first warning, else gamma ray. */
  function show(index, field=null) {
    state.selected = index;
    const at = field ? issueAt(index, field) : issues().findIndex(item => item.index === index);
    focus.issue = at == null || at < 0 ? null : at;
    focus.field = field || (focus.issue == null ? 'GR_API' : issues()[focus.issue].field);
    render();
  }
  return {
    show, refresh, render, renderLedger,
    /** Keep the reading the person had open, unless another sample was selected meanwhile. */
    enter() {
      const item = issue();
      if (item ? item.index != null && item.index !== state.selected : focus.index !== state.selected) show(state.selected); else render();
      if (!loaded) refresh();
    },
    leave() { focus.index = state.selected; closeList(); },
    load() { notes.clear(); outcome = null; loaded = false; failed = ''; run++; forecastRun++; focus.issue = null; focus.index = focus.place = -1; renderLedger(); if (state.step === 'correct') { show(state.selected, CURVE_KEYS.includes(focus.field) ? focus.field : null); refresh(); } },
    openList(kind) { focus.queue = kind; focus.place = -1; const first = entries()[0]; if (first && !entries().some(isCurrent)) open(first); else render(); },
    changes,
    /** The first choice that was made but not added, so it is not lost without a word. */
    unfinished() {
      const key = notes.keys().next().value;
      if (key == null) return null;
      const [sample, field] = key.split('|');
      return {index: rows().findIndex(row => String(row.sample) === sample), sample, field, name: name(field)};
    },
  };
}
