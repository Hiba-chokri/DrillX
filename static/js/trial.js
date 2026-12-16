// Testing mode: what was planted next to what the detector reported. The numbers come from the
// trial on the server. A score is shown only when it was measured.

const GROUPS = [
  ['One reading', ['missing_cell', 'text_value', 'negative_value', 'spike']],
  ['Detector packet', ['invalid_counts', 'spectrum_mismatch']],
  ['Order of the log', ['time_reversal', 'depth_repeat', 'frozen_signal']],
  ['Whole file', ['missing_column', 'duplicate_id']],
];
const NEEDS = {spike: 'Needs a GR factor', spectrum_mismatch: 'Needs a raw spectrum', time_reversal: 'Needs recorded times', invalid_counts: 'Needs detector counts',
  duplicate_id: 'The file should be rejected. Test it alone.'};
/** The error types the server offers, in groups. A type this page does not know is still listed. */
export function groupTypes(types) {
  const known = GROUPS.flatMap(([, keys]) => keys), rest = Object.keys(types).filter(key => !known.includes(key));
  return [...GROUPS, ['Other', rest]].map(([title, keys]) => ({title, items: keys.filter(key => key in types).map(key => ({key, label: types[key], needs: NEEDS[key] || ''}))})).filter(group => group.items.length);
}
export const pct = value => typeof value === 'number' && Number.isFinite(value) ? `${(value * 100).toFixed(1)}%` : 'not scored';

/** Each score with the counts it was made of, or no formula when nothing was measured. */
export function scoreLines(report) {
  const scored = report.assessable, caught = report.caught.length, missed = report.missed.length, extra = report.additional.length;
  const sum = (a, b) => `${a} ÷ (${a} + ${b})`;
  return [
    {name: 'Recall', value: pct(scored ? report.recall : null), means: 'Planted errors that were caught', sum: scored ? `${sum(caught, missed)}: caught ÷ (caught + missed)` : ''},
    {name: 'Precision', value: pct(scored ? report.precision : null), means: 'Alerts that point at a planted error', sum: !scored ? '' : caught + extra ? `${sum(caught, extra)}: caught ÷ (caught + unrelated flags)` : 'No alert was raised, which counts as zero'},
    {name: 'F1', value: pct(scored ? report.f1 : null), means: 'Both in one number', sum: scored ? `${2 * caught} ÷ (${2 * caught} + ${missed} + ${extra}): 2 × caught ÷ (2 × caught + missed + unrelated flags)` : ''},
  ];
}
/** The detector's issue that matches a planted event, by the same rule as the score. */
export function reportedFor(event, issues) {
  return issues.find(issue => event.codes.includes(issue.code) && (event.sample == null ? issue.field === event.field
    : event.type === 'frozen_signal' ? issue.field === event.field && Math.abs(issue.sample - event.sample) < 9 : issue.sample === event.sample));
}
/** Events and flags in the groups of the report. */
export function groupEvents(result) {
  const r = result.report, rejections = result.answer_key.filter(event => !event.codes.length);
  return {caught: r.caught, missed: r.missed, unrelated: r.additional, unassessed: [...r.unassessable || [], ...r.not_assessed || []],
    rejections, accepted: r.missed_rejections || []};
}

export function trialReport(result, {esc, labels}) {
  const r = result.report, groups = groupEvents(result), scored = r.assessable, total = groups.caught.length + groups.missed.length;
  const count = (n, one, many=`${one}s`) => `${n} ${n === 1 ? one : many}`;
  const where = item => item.sample == null ? 'Whole run' : `#${item.sample}`;
  const was = value => value == null ? 'nothing' : value === '' ? 'blank' : esc(value);
  const change = event => event.type === 'missing_column' ? `The column ${esc(event.column)} was removed` : event.type === 'frozen_signal' ? `${was(event.original)} → ${was(event.injected)}, repeated for 9 readings` : `${was(event.original)} → ${was(event.injected)}`;
  const planted = (event, said) => `<li><details><summary><b>${where(event)}</b> ${esc(event.column || event.field)} <span>${change(event)}</span></summary>
    <dl><dt>Planted</dt><dd>${esc(labels[event.type] || event.type)}. ${change(event)}${event.row ? `. File row ${event.row}` : ''}.</dd><dt>Detector</dt><dd>${said}</dd></dl></details></li>`;
  const limit = 200, list = (items, line) => `<ul>${items.slice(0, limit).map(line).join('')}</ul>${items.length > limit ? `<p>${items.length - limit} more are in the saved report of this run.</p>` : ''}`;
  const group = (kind, title, note, items, line) => items.length ? `<details class="trial-group ${kind}"${kind === 'missed' || kind === 'unrelated' || kind === 'unassessed' ? ' open' : ''}><summary>${title} <b>${items.length}</b></summary>${note ? `<p>${note}</p>` : ''}${list(items, line)}</details>` : '';
  const said = event => { const issue = reportedFor(event, r.matched_issues); return issue ? `${esc(issue.explanation)} <code>${esc(issue.code)}</code>` : 'Reported.'; };
  const marks = (kind, items) => items.slice(0, limit).map(() => `<i class="${kind}"></i>`).join('');
  const rejected = r.rejected ? `<div class="trial-rejected ${r.expected_rejection ? '' : 'trouble'}"><h4>${r.expected_rejection ? 'The file was rejected, as it should be' : 'The file was rejected, which was not expected'}</h4><p>${esc(r.rejection.message)}</p><p>DrillX refuses the whole file, so no reading in it was checked.</p></div>` : '';
  const accepted = groups.accepted.length ? `<div class="trial-rejected trouble"><h4>The file should have been rejected</h4><p>${count(groups.accepted.length, 'reused sample ID')} went through.</p></div>` : '';
  const types = Object.entries(r.by_type || {}).map(([key, type]) => `<tr><th scope="row">${esc(labels[key] || key)}${type.reason ? `<small>${esc(type.reason)}</small>` : ''}</th><td>${type.requested}</td><td>${type.injected}</td><td>${type.caught ?? (key === 'duplicate_id' && type.injected ? r.rejected ? 'Rejected' : 'Accepted' : 'Not scored')}</td></tr>`).join('');
  return `<h3 tabindex="-1">How many planted errors did DrillX catch?</h3>
    <p class="trial-answer"><strong>${scored ? `${groups.caught.length} of ${total}` : 'Not scored'}</strong> <span>${scored ? `${groups.missed.length} missed, ${count(groups.unrelated.length, 'unrelated flag')}` : esc(r.rejected ? `${count(r.injected_events, 'error was', 'errors were')} planted, then the file was rejected` : r.message || 'Nothing could be measured')}</span></p>
    ${scored || r.injected_events ? `<div class="trial-marks" aria-hidden="true">${marks('caught', groups.caught)}${marks('missed', groups.missed)}${marks('unassessed', groups.unassessed)}${scored ? '' : marks('unassessed', groups.rejections)}</div>` : ''}
    ${rejected}${accepted}
    <p class="trial-run">${esc(result.label)}. Seed ${result.seed}, rate ${result.rate}. ${r.calibration?.gr_factor ? `GR factor ${r.calibration.gr_factor}.` : 'No GR factor, so gamma spikes cannot be tested.'} The same file, errors, rate and seed always plant the same changes.</p>
    <dl class="trial-scores">${scoreLines(r).map(s => `<div><dt>${s.name}</dt><dd><strong${s.sum ? '' : ' class="none"'}>${s.value}</strong><span>${s.means}</span>${s.sum ? `<small>${s.sum}</small>` : ''}</dd></div>`).join('')}</dl>
    <table class="trial-types"><caption>By error type</caption><thead><tr><th scope="col">Error</th><th scope="col">Asked</th><th scope="col">Planted</th><th scope="col">Caught</th></tr></thead><tbody>${types}</tbody></table>
    ${group('missed', 'Missed', 'Planted, but the detector said nothing about it.', groups.missed, event => planted(event, 'No warning on this change.'))}
    ${group('unrelated', 'Unrelated flags', 'New warnings that do not match a planted error. They can still be right: the source can have real problems.', groups.unrelated, issue => `<li><details><summary><b>${where(issue)}</b> ${esc(issue.field)} <span>${esc(issue.label)}</span></summary><dl><dt>Detector</dt><dd>${esc(issue.explanation)} <code>${esc(issue.code)}</code></dd></dl></details></li>`)}
    ${group('unassessed', 'Could not be assessed', 'Left out of every score.', groups.unassessed, event => planted(event, esc(event.reason || 'The file was rejected before the detector could look at this reading.')))}
    ${group('caught', 'Caught', '', groups.caught, event => planted(event, said(event)))}
    ${group('rejections', 'Reused sample IDs', r.rejected ? 'The reader stops at the first one.' : '', groups.rejections, event => planted(event, r.rejected ? 'The reader refused the whole file.' : 'The file was accepted.'))}
    <p class="trial-run">${count(r.baseline_warnings, 'warning was', 'warnings were')} already in the source before anything was planted. They are left out of the scores. The list of planted errors is compared only after the detector has finished.</p>`;
}
