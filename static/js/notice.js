// On phones a notification takes its own line in the page. Nothing lies under it, so it cannot
// cover a chart, the selected-value bar or a button.

/**
 * Pick the place for a notification. `tops` holds the viewport y of every place where it can go,
 * [top, bottom] is the part of the screen that is free, and `focus` is where the person is working.
 */
export function noticeSlot(tops, {top, bottom, height, focus}) {
  const outside = y => Math.max(top - y, y + height - bottom, 0);
  let best = -1;
  tops.forEach((y, i) => {
    if (best < 0) { best = i; return; }
    const worse = outside(y) - outside(tops[best]);
    if (worse < 0 || !worse && Math.abs(y - focus) < Math.abs(tops[best] - focus)) best = i;
  });
  return best;
}

// Block-level places only: a notice inside a row of controls would squeeze them.
const PLACES = `.intro > *, #dropzone + *, .preview-offline, .data-note,
  .log-header, .workspace-grid, .viewer-toolbar, .replay-bar, .viewer-foot, .corrections-card, #processing-form, #processing-form > *, .provenance, .workflow-footer,
  .decide, .decision, .decision-body, .decision-body > *, #decision-form, #decision-form > *, .ledger, .ledger > *,
  .report > *, .report section > *, .report form > *, .page-footer`;
const DIALOG_PLACES = '#selection-body > *, form > *, dialog > *:not(.close-dialog):not(form)';

const shown = element => element.getClientRects().length > 0 && getComputedStyle(element).position !== 'absolute';
const stacked = element => {
  const {display, flexDirection} = getComputedStyle(element.parentElement);
  return display !== 'grid' && (display !== 'flex' || flexDirection.startsWith('column'));
};

/** Move `toast` into the page next to the control in use, or into the dialog that is open. */
export function placeNotice(toast, bar) {
  const dialog = [...document.querySelectorAll('dialog[open]')].at(-1);
  const places = [...(dialog || document).querySelectorAll(dialog ? DIALOG_PLACES : PLACES)].filter(place => place !== toast && shown(place) && stacked(place));
  if (!places.length) return false;
  const box = document.activeElement?.getBoundingClientRect(), inUse = box && document.activeElement !== document.body && box.bottom > 0 && box.top < innerHeight;
  const frame = dialog?.getBoundingClientRect(), barTop = !dialog && bar.getClientRects().length ? bar.getBoundingClientRect().top : innerHeight;
  const index = noticeSlot(places.map(place => place.getBoundingClientRect().top),
    {top: Math.max(0, frame?.top ?? 0), bottom: Math.min(barTop, frame?.bottom ?? innerHeight), height: 72, focus: inUse ? box.bottom : innerHeight / 2});
  places[index].before(toast);
  return true;
}
