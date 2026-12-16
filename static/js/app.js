import {initPreview} from './preview.js';
import {briefReading, createSpectra, createTracks, depthKey, exportSpectrum, fmt, nearestIndex, nice, paintHeatmap, present, readingCell, spectrumPath, spectrumPeak} from './log-view.js';
import {placeNotice} from './notice.js';
import {createCorrect} from './correct.js';
import {groupTypes, trialReport} from './trial.js';
const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const curves = [
  {key:'GR_API', name:'Gamma ray', short:'GR', unit:'API', color:'#9b874c', candidate:true},
  {key:'K_pct', name:'Potassium', short:'K', unit:'%', color:'#578bad'},
  {key:'U_ppm', name:'Uranium', short:'U', unit:'ppm', color:'#5a9269'},
  {key:'Th_ppm', name:'Thorium', short:'Th', unit:'ppm', color:'#c37c64'},
];
const state = {data:null, selected:0, sorted:[], position:[], flagged:[], rawPeak:1, tab:'tracks', step:'upload', dirty:false, edits:[], approvals:[], suggestions:[], page:0,
  replay:{timeline:null, position:0, timer:null, playing:false}, testDatasetId:null};
let testRun=0;  // increases on every test run or dataset change; older responses are ignored
const icons = {
  grid:'<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  flask:'<path d="M9 3h6m-5 0v6L3.8 19a1.4 1.4 0 0 0 1.2 2h14a1.4 1.4 0 0 0 1.2-2L14 9V3M7.5 13h9"/>',
  book:'<path d="M12 6c-3-2-6-2-10-1v14c4-1 7-1 10 1 3-2 6-2 10-1V5c-4-1-7-1-10 1Zm0 0v14"/>',
  diagonal:'<path d="M5 19 19 5M6 5h13v13"/>',
  pulse:'<path d="M1 12h5L9 3l5 18 3-12 2 3h4"/>',
  upload:'<path d="M12 16V3m-5 5 5-5 5 5M4 15v5a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-5"/>',
  up:'<path d="M12 20V5m-6 6 6-6 6 6"/>',
  down:'<path d="M12 4v15m-6-6 6 6 6-6"/>',
  play:'<path d="M7 4.5v15l12-7.5Z" fill="currentColor"/>',
  pause:'<path d="M8 5v14M16 5v14" stroke-width="3.4"/>',
  restart:'<path d="M4 5v6h6M4.6 11a8 8 0 1 1-.4 4"/>',
  layers:'<path d="m12 3 10 5-10 5L2 8Zm-9 9 9 5 9-5M3 16l9 5 9-5"/>',
  plus:'<path d="M12 5v14M5 12h14"/>',
  arrow:'<path d="M4 12h16m-6-6 6 6-6 6"/>',
  file:'<path d="M14 2H5v20h14V7Zm0 0v6h5M8 12h8m-8 4h8"/>',
  sliders:'<path d="M4 7h6m4 0h6M4 17h10m4 0h2M10 3v8m8 2v8"/>',
  download:'<path d="M12 3v13m-5-5 5 5 5-5M4 16v5h16v-5"/>',
  shield:'<path d="m12 2 8 3v6c0 6-8 11-8 11S4 17 4 11V5Zm-4 9 3 3 5-6"/>',
  help:'<circle cx="12" cy="12" r="9"/><path d="M9 9a3 3 0 0 1 6 0c0 2-3 2-3 4m0 3v1"/>',
  check:'<path d="m5 12 4 4L19 6"/>',
  edit:'<path d="m16 3 5 5-12 12-6 1 1-6Zm-3 3 5 5M3 21h18"/>',
  info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v6m0-10v1"/>',
  chart:'<path d="M3 3v18h18M6 15l4-7 4 9 7-12"/>',
  table:'<rect x="3" y="4" width="18" height="16" rx="1"/><path d="M3 9h18M3 14h18M9 4v16M15 4v16"/>',
};
function renderIcons(root=document) {
  root.querySelectorAll('[data-icon]').forEach(el => {
    el.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[el.dataset.icon] || icons.file}</svg>`;
  });
}
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let toastTimer;
// Touch screens and narrow windows show a notification in the page, where it covers nothing.
const inPage=matchMedia('(max-width: 820px), (pointer: coarse)');
function toast(message, error=false) {
  const box=$('#toast');
  box.className=error?'error':'';
  box.textContent=message;
  seatToast();
  clearTimeout(toastTimer);
  toastTimer=setTimeout(hideToast,error?9000:4500);
}
function seatToast() {
  const box=$('#toast');
  box.hidden=true;
  const inline=inPage.matches && placeNotice(box,$('#selected-bar'));
  if(!inline)document.body.append(box);
  box.classList.toggle('inline',inline);
  box.hidden=false;
  if(inline)box.scrollIntoView({block:'nearest'});
}
// A press in progress, or one that has just ended, must not have the page move under it.
let pressing=false,released=0;
addEventListener('pointerdown',()=>{pressing=true;},true);
for(const event of ['pointerup','pointercancel'])addEventListener(event,()=>{pressing=false;released=performance.now();},true);
function hideToast() {
  const box=$('#toast'),next=box.nextElementSibling;
  if(!box.classList.contains('inline')){box.hidden=true;return;}
  if(pressing || performance.now()-released<800){toastTimer=setTimeout(hideToast,400);return;}
  // Above the screen, the line closes without moving what the person is looking at.
  const passed=box.getBoundingClientRect().bottom<=0,top=next?.getBoundingClientRect().top;
  box.hidden=true;
  if(passed && next)window.scrollBy(0,next.getBoundingClientRect().top-top);
}
async function api(url, options={}) {
  const response=await fetch(url, options);
  const data=await response.json();
  if(!response.ok) throw new Error(data.error || 'The request failed. Please try again.');
  return data;
}
async function busy(message, action) {
  $('#busy-text').textContent=message;
  $('#busy').hidden=false;
  document.body.setAttribute('aria-busy','true');
  try { return await action(); }
  catch(error) { toast(error.message,true); return null; }
  finally { $('#busy').hidden=true; document.body.removeAttribute('aria-busy'); }
}
function switchStep(step, scroll=true) {
  if(step!=='upload' && !state.data) return;
  if(state.step==='correct' && step!=='correct')correct.leave();
  state.step=step;
  document.body.dataset.screen=step;
  $('#stage-title').textContent=({review:'Review acquisition',correct:'Correct measurements',export:'Export results'})[step] || '';
  $('#resume').hidden=!state.data;
  if(step!=='review')stopReplay();
  $('#upload-view').hidden=step!=='upload';
  $('#workspace-view').hidden=!['review','correct'].includes(step);
  $('#export-view').hidden=step!=='export';
  const order=['upload','review','correct','export'];
  $$('.step').forEach(el=>{
    el.classList.toggle('active',el.dataset.step===step);
    el.classList.toggle('done',Boolean(state.data)&&order.indexOf(el.dataset.step)<order.indexOf(step));
    el.disabled=el.dataset.step!=='upload' && !state.data;
    if(el.dataset.step===step) el.setAttribute('aria-current','step'); else el.removeAttribute('aria-current');
  });
  if(step==='export') renderResult();
  placeSelection();
  if(step==='review'){layoutTab();showSelection(true);}
  if(step==='correct')correct.enter();
  if(scroll)window.scrollTo({top:0});
  // A notification about the last step follows the person to the next screen.
  if(!$('#toast').hidden)seatToast();
}
/** Put the saved settings in the form. */
function fillSettings() {
  const data=state.data;
  $('#hole-id').value=data.metadata.hole_id;
  $('#run-id').value=data.metadata.run_id;
  $('#depth-shift').value=data.options.depth_shift;
  $('#smoothing').value=String(data.options.smooth_m);
  $('#despike').checked=data.options.despike;
  $('#chi2-limit').value=data.options.chi2_limit;
  $('#speed-limit').value=data.options.speed_limit;
  $('#flat-run-min').value=data.options.flat_run_min ?? 7;
  const factor=data.metadata.calibration?.GR_factor;
  $('#gr-factor').value=factor ?? '';
  $('#gr-factor').disabled=data.metadata.format==='TFD';
  $('#gr-factor-note').textContent=data.metadata.format==='TFD'?`From the TFD header: ${factor}`:
    factor?'Supplied for this CSV run. Confirm it matches the logger.':'Unknown: the GR consistency check is skipped.';
}
function acceptDataset(data, initial=false, sample=null) {
  const keep=initial ? sample : state.data?.raw[state.selected]?.sample;
  state.data=data;
  state.edits=data.edits.map(edit=>({...edit}));
  state.approvals=(data.approvals||[]).map(a=>({sample:a.sample,field:a.field,value:a.value}));
  state.suggestions=[];
  stopReplay(true);
  if(data.id!==state.testDatasetId){state.testDatasetId=data.id;resetTestReport();}  // never show another dataset's score
  state.dirty=false;
  state.sorted=data.processed.map((_,i)=>i).sort((a,b)=>data.processed[a].depth_m-data.processed[b].depth_m);
  state.position=[];
  state.sorted.forEach((index,p)=>state.position[index]=p);
  const kept=keep==null ? -1 : data.raw.findIndex(r=>r.sample===keep);
  state.selected=kept<0 ? state.sorted[0] : kept;
  state.page=0;
  state.flagged=state.sorted.filter(i=>isFlagged(data.processed[i]));
  state.rawPeak=(spectrumPeak(data.spectra)||1)*1.04;
  try {localStorage.setItem('drillx-dataset',data.id);} catch {}
  fillSettings();
  $('#dataset-name').textContent=data.metadata.filename;
  $('#dataset-subtitle').textContent=`${data.metadata.hole_id} / ${data.metadata.run_id} · ${data.metadata.tool} · ${data.metadata.format}`;
  const origin=data.metadata.data_origin||'unknown';
  $('#data-origin').textContent=origin==='field'?'Field acquisition':origin==='unknown'?'Origin not declared':origin==='mixed'?'Mixed origin':`${origin[0].toUpperCase()}${origin.slice(1)} data — not field measurements`;
  $('#data-origin').className='badge origin-badge '+(origin==='field'?'green':origin==='unknown'?'neutral':'amber');
  $('#data-origin').title=`Data origin: ${origin} (${data.metadata.data_origin_source||'not declared'})`;
  $('#revision-label').textContent=`Revision ${data.history.length}`;
  $('#depth-slider').max=data.raw.length-1;
  $('#source-notes').innerHTML=data.metadata.warnings.map(w=>`<li>${esc(w)}</li>`).join('');
  renderStats(); renderCharts(); renderTable(); renderReview(); correct.load(); renderDirty(); showSelection(true);
  $$('.step').forEach(el=>el.disabled=false);
  if(initial) { switchStep('review'); switchTab('tracks'); }
}
function renderStats() {
  const data=state.data, depths=data.processed.map(r=>r.depth_m);
  const depthSpan=Math.max(...depths)-Math.min(...depths);
  const flagged=data.processed.filter(r=>r.qc_flags.length).length;
  const spectra=data.spectra.filter(Boolean).length;
  const spacing=state.sorted.slice(1).map((i,p)=>data.processed[i].depth_m-data.processed[state.sorted[p]].depth_m).sort((a,b)=>a-b);
  const median=spacing.length?spacing[Math.floor(spacing.length/2)]:0;
  $('#stats').innerHTML=`<div class="stat"><span><i>Total </i>measurements</span><strong>${data.raw.length.toLocaleString()}</strong><small>All acquisition records retained</small></div>
    <div class="stat"><span>Logged<i> interval</i></span><strong>${fmt(depthSpan)}<small>m</small></strong><small>${fmt(Math.min(...depths))} – ${fmt(Math.max(...depths))} m depth</small></div>
    <div class="stat"><span>Median <i>depth </i>step</span><strong>${fmt(median*100,1)}<small>cm</small></strong><small>${spectra} available raw spectra</small></div>
    <button type="button" class="stat review-count ${flagged?'warning':''}" title="Show original validation issues"><span><i>Measurements </i>to review</span><strong>${flagged}<small>/ ${data.raw.length}</small></strong><small>${flagged?'Missing, negative or threshold flags':'No current quality flags'}</small></button>`;
}
const isFlagged=row=>(row.original_flags||row.qc_flags).length>0;
const rowAt=index=>state.data.processed[index];
/** One sentence for assistive technology, shared by every depth control. */
function describe(index) {
  const row=rowAt(index);
  return `Sample ${row.sample}, ${fmt(row.depth_m)} metres. ${curves.map(c=>`${c.short}${c.candidate?' candidate':''} ${present(row[c.key])?`${fmt(row[c.key])} ${c.unit}`:'no reading'}`).join(', ')}`;
}
function renderSelected() {
  const row=rowAt(state.selected),recorded=state.data.raw[state.selected],spectrum=state.data.spectra[state.selected];
  $('#selected-id').textContent=`#${row.sample}`;
  $('#selected-depth').textContent=fmt(row.depth_m);
  const position=state.position[state.selected];
  $('#depth-slider').value=position;
  $('#depth-slider').setAttribute('aria-valuetext',describe(state.selected));
  $('#step-up').disabled=position===0;$('#step-down').disabled=position===state.sorted.length-1;
  $('#selected-curves').innerHTML=curves.map(c=>{
    const value=row[c.key],before=recorded[c.key],error=recorded[`${c.key}_err`],status=row.status?.[c.key];
    const notes=[c.candidate?'Candidate value':present(error)?`± ${fmt(error)} original`:'No uncertainty recorded'];
    if(before!==value)notes.push(`Original ${present(before)?fmt(before):'missing'}`);
    return `<div class="selected-curve"><dt><i class="curve-dot" style="background:${c.color}"></i>${esc(c.name)}</dt><dd><strong${present(value)?'':' class="none"'}>${present(value)?`${fmt(value)}<small>${c.unit}</small>`:'No reading'}</strong>${notes.map(n=>`<small>${esc(n)}</small>`).join('')}${status&&status!=='ok'&&status!=='missing'?`<span class="status-tag ${esc(status)}">${esc(status)}</span>`:''}</dd></div>`;
  }).join('');
  const attached=state.data.spectra.some(Boolean);
  $('#packet').innerHTML=`<div class="packet-head"><span>Raw spectrum</span><strong>${spectrum?`${fmt(spectrum.reduce((a,b)=>a+b,0),0)} counts`:attached?'Missing':'Not attached'}</strong></div>${spectrum
    ?`<svg viewBox="0 0 512 100" preserveAspectRatio="none" role="img" aria-label="Raw spectrum of sample ${row.sample}, channels 0 to ${spectrum.length-1}"><path class="area" d="${spectrumPath(spectrum,state.rawPeak,512,100)}V100H0Z"/><path class="curve" d="${spectrumPath(spectrum,state.rawPeak,512,100)}"/></svg><div class="packet-axis" aria-hidden="true"><span>0</span><span>Raw channel</span><span>${spectrum.length-1}</span></div>`
    :`<p class="no-packet">${attached?'No raw spectrum recorded at this depth. This is a gap, not a zero count.':'Attach a matching spectrum CSV to see it here.'}</p>`}`;
  const original=row.original_flags||row.qc_flags;
  $('#selected-qc').textContent=original.length?`Original flags: ${original.join(' · ')}`:'No quality flags';
  $('#selected-qc').className='qc-status'+(original.length?' warning':'');
  const onlyThis=state.flagged.length===1 && state.flagged[0]===state.selected;
  $('#next-flag').hidden=!state.flagged.length || onlyThis;
  $('#next-flag').textContent=`Next flag (${state.flagged.length})`;
  $('#sample-detail').innerHTML=[['Counts',present(row.counts)?fmt(row.counts,0):'No reading'],['Live time',present(row.live_s)?`${fmt(row.live_s,3)} s`:'No reading'],['Chi²',present(row.chi2)?fmt(row.chi2):'No reading']].map(([k,v])=>`<span>${k} <b>${v}</b></span>`).join('')
    +(row.manual?`<span>Corrected by hand: ${esc((row.manual_fields||[]).join(', '))}</span>`:'');
  $('#viewer-foot-text').textContent=`${state.data.processed.length} measurements · ${state.data.metadata.hole_id} / ${state.data.metadata.run_id}`;
  $('#selected-bar').innerHTML=`<span class="bar-depth"><strong>${fmt(row.depth_m)}<small> m</small></strong><small><span class="sr-only">Sample </span>#${row.sample}</small></span>${curves.map(c=>`<span class="bar-value"><small><i class="curve-dot" style="background:${c.color}"></i>${c.short} ${c.unit}</small><b${present(row[c.key])?'':' class="none"'}>${briefReading(row[c.key])}</b></span>`).join('')}<span class="bar-more"><span class="sr-only">Open details</span><span data-icon="up"></span></span>`;
  renderIcons($('#selected-bar'));
}
/** The sample is the one selection. Every view below reads state.selected. */
function select(index,replaying=false) {
  if(!(index>=0 && index<state.data.raw.length))return;
  if(state.replay.playing && !replaying){
    if(index===state.selected)return;
    stopReplay();
    replayStatus(`Replay paused. Play continues from sample #${rowAt(index).sample}.`);
  }
  state.selected=index;
  showSelection();
}
/** `arriving` brings the sample into view after a tab, step or dataset change. */
function showSelection(arriving=false) {
  renderSelected();
  if(state.tab==='tracks')tracks.select(state.selected);
  if(state.tab==='spectrum')spectraView.select(state.selected);
  if(state.tab==='table')followTable(arriving);
  if(state.tab==='review')followIssues(arriving);
  drawLead();
}
function move(samples) {
  const last=state.sorted.length-1;
  select(state.sorted[Math.max(0,Math.min(last,state.position[state.selected]+samples))]);
}
const pickDepth=depth=>select(nearestIndex(state.sorted,state.data.processed,depth));
function nextFlag() {
  const here=state.position[state.selected];
  select(state.flagged.find(i=>state.position[i]>here) ?? state.flagged[0]);
}
/** Scroll only the list that holds the row. The page stays where it is. */
function bringIntoView(row,list,center) {
  if(!row || list.scrollHeight<=list.clientHeight)return;
  const head=list.querySelector('thead')?.offsetHeight||0,box=list.getBoundingClientRect(),at=row.getBoundingClientRect();
  const top=at.top-box.top-head,bottom=at.bottom-box.bottom;
  if(center)list.scrollTop+=top-(box.height-head-at.height)/2;
  else if(top<0)list.scrollTop+=top;
  else if(bottom>0)list.scrollTop+=bottom;
}
/** The orange line leaves the plot, or the selected row, and ends at the pinned depth. */
function drawLead() {
  const lead=$('#lead'),grid=$('.workspace-grid').getBoundingClientRect();
  let y=null;
  if(state.step==='review' && !phone.matches && state.data){
    if(state.tab==='tracks')y=tracks.lineY;
    else if(state.tab==='spectrum')y=spectraView.lineY;
    else {
      const row=$(state.tab==='table'?'#table-body tr.selected':'#review-panel tr.selected'),list=$(state.tab==='table'?'#table-scroll':'#review-panel');
      const at=row?.getBoundingClientRect(),box=list.getBoundingClientRect();
      if(at && at.height && at.top+at.height/2>box.top+30 && at.top+at.height/2<box.bottom)y=at.top+at.height/2;
    }
  }
  lead.toggleAttribute('hidden',y==null);
  if(y==null)return;
  const to=$('#selected-depth').getBoundingClientRect(),from=$('#selection-card').getBoundingClientRect().left-grid.left;
  const start=y-grid.top,end=to.top+to.height/2-grid.top,r=Math.min(7,Math.abs(end-start)/2),way=Math.sign(end-start)||1;
  lead.querySelector('path').setAttribute('d',`M${from} ${start}h${15-r}q${r} 0 ${r} ${way*r}V${end-way*r}q0 ${way*r} ${r} ${way*r}h${8-r/2}`);
  lead.querySelector('circle').setAttribute('transform',`translate(${from+23+r/2} ${end})`);
}
function depthBounds() {
  const depths=[...state.data.raw,...state.data.processed].map(r=>r.depth_m);
  const min=Math.min(...depths),max=Math.max(...depths),step=nice((max-min || 1)/6);
  return {min:Math.floor(min/step)*step,max:Math.ceil((max===min?max+1:max)/step)*step,step};
}
const chartLayout={width:900,height:710,left:62,top:68,bottom:675};
/** The four tracks as a fixed picture for PNG and print. */
function svgTracks() {
  const {width:W,height:H,left:L,top:T,bottom:B}=chartLayout;
  const tw=(W-L-18)/4, bounds=depthBounds(), y=d=>T+(d-bounds.min)/(bounds.max-bounds.min)*(B-T);
  const raw=state.data.raw.slice().sort((a,b)=>a.depth_m-b.depth_m);
  const processed=state.sorted.map(i=>state.data.processed[i]);
  let content=`<rect width="${W}" height="${H}" fill="white"/><text x="10" y="45" fill="#8c9a82" font-size="11">Depth</text><text x="10" y="60" fill="#a1ad98" font-size="10">m ↓</text>`;
  for(let d=bounds.min;d<=bounds.max+bounds.step/10;d+=bounds.step){
    content+=`<line x1="${L}" y1="${y(d)}" x2="${W-18}" y2="${y(d)}" stroke="#e9eee4"/><text x="${L-12}" y="${y(d)+4}" text-anchor="end" font-size="11" fill="#8b9980">${fmt(d,d%1?1:0)}</text>`;
  }
  curves.forEach((curve,j)=>{
    const left=L+j*tw+10,right=L+(j+1)*tw-10;
    let values=[...raw,...processed].map(r=>r[curve.key]).filter(present);
    if($('#show-errors').checked && j>0){
      for(const r of raw) if(present(r[curve.key])&&present(r[curve.key+'_err']))values.push(r[curve.key]+r[curve.key+'_err'],r[curve.key]-r[curve.key+'_err']);
    }
    const low=Math.min(0,...values),high=nice(Math.max(1,...values)*1.06),min=low<0?-nice(-low):0;
    const x=v=>left+(v-min)/(high-min)*(right-left);
    const path=rows=>{let started=false;return rows.map(r=>{if(!present(r[curve.key])){started=false;return '';}const p=`${x(r[curve.key]).toFixed(2)} ${y(r.depth_m).toFixed(2)}`;const c=started?'L':'M';started=true;return c+p;}).join(' ');};
    const clip=`clip-${j}`;
    content+=`<defs><clipPath id="${clip}"><rect x="${left}" y="${T}" width="${right-left}" height="${B-T}"/></clipPath></defs><rect x="${left}" y="6" width="${right-left}" height="50" rx="3" fill="${curve.color}0c"/><circle cx="${left+13}" cy="20" r="3" fill="${curve.color}"/><text x="${left+23}" y="24" font-size="12" font-weight="600" fill="${curve.color}">${curve.name}</text><text x="${left+13}" y="43" font-size="10" fill="#8d9c81">${min}</text><text x="${right-10}" y="43" text-anchor="end" font-size="10" fill="#8d9c81">${high} ${curve.unit}${curve.candidate?'*':''}</text>`;
    for(let k=0;k<=4;k++)content+=`<line x1="${left+(right-left)*k/4}" y1="${T}" x2="${left+(right-left)*k/4}" y2="${B}" stroke="#f0f3eb"/>`;
    if($('#show-errors').checked && j>0){
      const groups=[];let group=[];
      for(const r of raw){if(present(r[curve.key])&&present(r[curve.key+'_err']))group.push(r);else{if(group.length)groups.push(group);group=[];}}if(group.length)groups.push(group);
      for(const g of groups){const pts=[...g.map(r=>`${x(r[curve.key]+r[curve.key+'_err'])},${y(r.depth_m)}`),...g.slice().reverse().map(r=>`${x(r[curve.key]-r[curve.key+'_err'])},${y(r.depth_m)}`)].join(' ');content+=`<polygon points="${pts}" fill="${curve.color}" opacity=".10" clip-path="url(#${clip})"/>`;}
    }
    content+=`<path d="${path(raw)}" fill="none" stroke="#a7b2a0" stroke-width="1.2" stroke-dasharray="3 3" clip-path="url(#${clip})"/><path d="${path(processed)}" fill="none" stroke="${curve.color}" stroke-width="1.8" stroke-linejoin="round" clip-path="url(#${clip})"/>`;
    if(!values.length)content+=`<text x="${(left+right)/2}" y="${(T+B)/2}" text-anchor="middle" font-size="12" fill="#a0ab96">No data</text>`;
  });
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" font-family="Arial, sans-serif" role="img" aria-label="Gamma ray, potassium, uranium and thorium curves by depth">${content}</svg>`;
}
function viewOf(extra={}) {
  return {raw:state.data.raw,rows:state.data.processed,order:state.sorted,position:state.position,selected:state.selected,flagged:isFlagged,describe,...extra};
}
function renderCharts() {
  const errors=$('#show-errors').checked;
  $('#uncertainty-key').hidden=!errors;
  tracks.load(viewOf({errors}));
  renderSpectrum();
}
function renderSpectrum() {
  const kind=$('#spectrum-kind').value,meta=state.data.metadata;
  $('#spectrum-caption').textContent=`${state.data[kind].filter(Boolean).length} of ${state.data.raw.length} samples`;
  $('#energy-label').innerHTML=kind==='stabilized' && present(meta.energy_step_keV)?`Stabilized bin <small>file declares ${meta.energy_step_keV} keV per bin, unverified</small>`:kind==='stabilized'?'Stabilized bin':'Raw channel';
  spectraView.load(viewOf({kind,spectra:state.data[kind]}));
}
const tableRows=()=>state.sorted.filter(i=>!$('#flagged-only').checked || state.data.processed[i].qc_flags.length);
function renderTable() {
  const rows=tableRows();
  const pages=Math.max(1,Math.ceil(rows.length/25));state.page=Math.min(state.page,pages-1);
  $('#table-count').textContent=`${rows.length} measurements`;
  $('#table-body').innerHTML=rows.slice(state.page*25,(state.page+1)*25).map(i=>{
    const r=state.data.processed[i];
    return `<tr data-index="${i}" tabindex="-1"><td>#${r.sample}</td><td>${fmt(r.depth_m)}</td>${curves.map(c=>`<td class="cell-${esc(r.status?.[c.key]||'ok')}">${readingCell(r[c.key])}</td>`).join('')}<td><span class="badge ${r.qc_flags.length?'amber':r.manual?'green':'neutral'}" title="${esc(r.qc_flags.join('; '))}">${r.qc_flags.length?`${r.qc_flags.length} flag${r.qc_flags.length>1?'s':''}`:r.manual?'Edited':'Clear'}</span></td><td class="status-cell">${statusSummary(r)}</td></tr>`;
  }).join('') || '<tr><td colspan="8">No measurements match this filter.</td></tr>';
  $('#page-label').textContent=`Page ${state.page+1} of ${pages}`;
  $('#previous-page').disabled=state.page===0;$('#next-page').disabled=state.page>=pages-1;
  markRows();
}
/** One row takes Tab: the selected one, or the first on the page. */
function markRows() {
  const rows=$$('#table-body tr[data-index]');
  let current=null;
  for(const row of rows){
    const on=Number(row.dataset.index)===state.selected;
    row.classList.toggle('selected',on);row.tabIndex=-1;
    if(on){row.setAttribute('aria-current','true');current=row;}else row.removeAttribute('aria-current');
  }
  if(rows.length)(current||rows[0]).tabIndex=0;
  return current;
}
function followTable(arriving=false) {
  const at=tableRows().indexOf(state.selected),row=rowAt(state.selected),page=Math.floor(at/25);
  $('#table-note').hidden=at>=0;
  if(at<0)$('#table-note').textContent=`Sample #${row.sample} at ${fmt(row.depth_m)} m stays selected. It has no current flags, so this filter hides it.`;
  if(at>=0 && page!==state.page){state.page=page;renderTable();}
  bringIntoView(markRows(),$('#table-scroll'),arriving);
}
function followIssues(arriving=false) {
  const rows=$$('#issues-body tr[data-index]').filter(row=>row.dataset.index!=='');
  let first=null;
  for(const row of rows){
    const on=Number(row.dataset.index)===state.selected;
    row.classList.toggle('selected',on);
    if(on){row.setAttribute('aria-current','true');first??=row;}else row.removeAttribute('aria-current');
  }
  const row=rowAt(state.selected);
  $('#issue-note').hidden=Boolean(first);
  $('#issue-note').textContent=`Sample #${row.sample} at ${fmt(row.depth_m)} m is selected. It has no validation issue.`;
  bringIntoView(first,$('#review-panel'),arriving);
}
function statusSummary(row) {
  if(!row.status)return '';
  const notable=curves.filter(c=>row.status[c.key]!=='ok');
  return notable.length?notable.map(c=>`<span class="status-tag ${esc(row.status[c.key])}">${c.short} ${esc(row.status[c.key])}</span>`).join(' '):'<span class="status-tag ok">ok</span>';
}
function issueValue(value) {
  if(value===null || value===undefined)return readingCell(null);
  if(value==='')return 'Empty';
  return typeof value==='number'?fmt(value,4):`“${esc(value)}”`;
}
function renderReview() {
  const data=state.data, checks=data.checks||{};
  const gr=checks.gr_consistency||{status:'skipped',reason:'Not run'};
  const totals=checks.spectrum_totals||{status:'skipped'};
  $('#review-checks').innerHTML=`<span class="badge ${gr.status==='run'?'green':'amber'}">GR check: ${gr.status==='run'?`factor ${gr.factor}, tolerance ${esc(gr.tolerance)}`:`skipped — ${esc(gr.reason||'')}`}</span>
    <span class="badge ${totals.status==='run'?'green':'neutral'}">Spectrum totals: ${totals.status}</span>
    <span class="badge neutral">${(data.issues||[]).length} issue(s)</span>`;
  $('#issues-body').innerHTML=(data.issues||[]).map(i=>`<tr data-index="${i.index??''}" class="severity-${esc(i.severity)}"${i.index==null?'':' tabindex="0"'}><td>${esc(i.code)}</td><td>${i.sample??'run'}</td><td>${i.depth_m==null?'—':fmt(i.depth_m)}</td><td>${esc(i.field)}</td><td>${issueValue(i.original)}</td><td>${esc(i.explanation)}</td><td>${esc(i.action)}${i.index==null?'':` <button type="button" class="text-button" data-decide="${i.index}" data-field="${esc(i.field)}" aria-label="Open sample ${i.sample}, ${esc(i.label)}, in Correct">Open in Correct</button>`}</td></tr>`).join('')
    || '<tr><td colspan="7">No validation issues.</td></tr>';
  $('#changes-body').innerHTML=(data.changes||[]).slice(0,500).map(c=>`<tr><td>${c.sample}</td><td>${fmt(c.depth_m)}</td><td>${esc(c.field)}</td><td>${readingCell(c.original,4)}</td><td>${readingCell(c.value,4)}</td><td>${esc(c.kind)}</td></tr>`).join('')
    || '<tr><td colspan="6">No values differ from the original readings.</td></tr>';
  // At phone widths, stack each issue with the actual table headers as labels.
  for(const table of $$('#review-panel .review-table')){
    const labels=Array.from(table.tHead.rows[0].cells,cell=>cell.textContent.trim());
    for(const row of table.tBodies[0].rows){
      if(row.cells.length>1)Array.from(row.cells).forEach((cell,i)=>cell.dataset.label=labels[i]);
    }
  }
  if(state.tab==='review')followIssues();
}
/** Settings in the form that the saved revision does not have yet. */
function settingChanges() {
  if(!state.data)return [];
  const {metadata,options}=state.data,metres=v=>`${fmt(Number(v))} m`,number=v=>String(Number(v)),list=[];
  const compare=(name,from,to,show=String)=>{if(from!==to)list.push({name,from:show(from),to:show(to)});};
  compare('Hole ID',metadata.hole_id,$('#hole-id').value.trim());
  compare('Run',metadata.run_id,$('#run-id').value.trim());
  compare('Depth shift',options.depth_shift,Number($('#depth-shift').value),metres);
  compare('Smoothing window',options.smooth_m,Number($('#smoothing').value),v=>v?metres(v):'None');
  compare('Chi² limit',options.chi2_limit,Number($('#chi2-limit').value),number);
  compare('Speed limit',options.speed_limit,Number($('#speed-limit').value),v=>`${number(v)} m/min`);
  compare('Flat-run readings',options.flat_run_min ?? 7,Number($('#flat-run-min').value),number);
  const factor=metadata.calibration?.GR_factor ?? null,typed=$('#gr-factor').value.trim();
  if(metadata.format!=='TFD' && typed && Number(typed)!==factor)list.push({name:'GR factor',from:factor==null?'Unknown':String(factor),to:typed});
  // The spike switch only matters on its own: choosing a replacement turns it on.
  if(options.despike!==$('#despike').checked && !state.approvals.length)compare('Suggest spike replacements',options.despike,$('#despike').checked,v=>v?'On':'Off');
  return list;
}
/** Pending changes, or a choice in Correct that was not added yet. */
const unsaved=()=>state.dirty || Boolean(state.data && correct.unfinished());
/** Every change to the draft ends here: what is pending, then what it would save. */
function markDirty() {renderDirty();correct.refresh(200);}
function renderDirty() {
  state.dirty=correct.changes().length+settingChanges().length>0;
  $('#pending-message').textContent=state.dirty?'You have pending corrections. Generate will apply them first.':'Your changes are saved. Generate a result when you are ready.';
  $('#pending-message').className=state.dirty?'pending':'';
  $('#save-status').textContent=state.dirty?'Pending corrections':'Original data preserved';
  $('#save-status').className='badge '+(state.dirty?'amber':'green');
  $('#apply-pending').hidden=!state.dirty;
  $('#edit-summary').hidden=!state.edits.length;
  $('#edit-summary').textContent=`${state.edits.length} manual correction${state.edits.length===1?'':'s'} ${state.dirty?'in this draft':'applied'}. Open Correct to change or remove one.`;
}
function optionsFromForm() {
  return {depth_shift:Number($('#depth-shift').value),smooth_m:Number($('#smoothing').value),despike:$('#despike').checked,
    chi2_limit:Number($('#chi2-limit').value),speed_limit:Number($('#speed-limit').value),flat_run_min:Number($('#flat-run-min').value)};
}
async function saveCalibration() {
  const value=$('#gr-factor').value.trim(),current=state.data.metadata.calibration?.GR_factor;
  if(state.data.metadata.format==='TFD' || !value || Number(value)===current)return state.data;
  return api(`/api/datasets/${state.data.id}/calibration`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({gr_factor:Number(value)})});
}
async function applyCorrections(reset=false) {
  if(!reset) {
    const open=correct.unfinished();
    if(open) {
      switchStep('correct');correct.show(open.index,open.field);
      toast(`Sample #${open.sample} ${open.name} has a choice you have not added. Add it, or choose Keep original.`,true);
      $('#decide-button').focus({preventScroll:true});
      return false;
    }
    if(!$('#processing-form').reportValidity())return false;
  }
  const result=await busy(reset?'Restoring original readings…':'Applying corrections…',async()=>{
    if(!reset)await saveCalibration();
    return api(`/api/datasets/${state.data.id}/process`,{
      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({options:reset?{}:optionsFromForm(),edits:reset?[]:state.edits,
        approvals:reset?[]:(optionsFromForm().despike?state.approvals:[]),metadata:{hole_id:$('#hole-id').value,run_id:$('#run-id').value}})
    });
  });
  if(!result)return false;
  acceptDataset(result);
  toast(reset?'Original readings restored. Processing history retained.':'Corrections applied and saved.');
  return true;
}
/** From Review to the decision on the same reading. */
function openCorrect(index,field=null) {
  const drawer=$('#selection-drawer');if(drawer.open)drawer.close();
  state.selected=index;
  switchStep('correct');
  correct.show(index,field);
  $('#decision-title').focus({preventScroll:true});
}
function layoutTab() {
  if(state.tab==='tracks')tracks.layout();
  if(state.tab==='spectrum')spectraView.layout();
}
function switchTab(tab) {
  state.tab=tab;
  $$('[data-tab]').forEach(el=>{el.classList.toggle('selected',el.dataset.tab===tab);el.setAttribute('aria-selected',String(el.dataset.tab===tab));});
  ['tracks','spectrum','table','review'].forEach(t=>$(`#${t}-panel`).hidden=t!==tab);
  $$('.view-tools').forEach(el=>el.hidden=el.dataset.for!==tab);
  layoutTab();
  if(tab==='table')renderTable();
  if(tab==='review')renderReview();
  showSelection(true);
}
// Recorded replay: frames in acquisition order at the recorded intervals.
function stopReplay(clear=false) {
  clearTimeout(state.replay.timer);
  setPlaying(false);
  if(clear){
    state.replay.timeline=null;state.replay.position=0;
    $('#replay-bar').style.removeProperty('--played');
    $('#replay-status').textContent='Replays the recorded file. Not a live connection.';
  }
}
function setPlaying(playing) {
  state.replay.playing=playing;
  $('#replay-play').innerHTML=`<span data-icon="${playing?'pause':'play'}"></span>${playing?'Pause':'Play'}`;
  renderIcons($('#replay-play'));
}
function replayStatus(message) {
  const t=state.replay.timeline;
  const problems=t&&t.problems.length?` · ${t.problems.length} timing problem(s): ${t.problems.slice(0,3).map(p=>`#${p.sample} ${p.code}`).join(', ')}`:'';
  $('#replay-status').textContent=message+problems;
}
function showFrame(position) {
  const t=state.replay.timeline, frame=t.frames[position];
  state.replay.position=position;
  select(frame.index,true);
  $('#replay-bar').style.setProperty('--played',t.duration_s?frame.offset_s/t.duration_s:0);
  replayStatus(`${state.replay.playing?'Recorded replay':'Paused'} · sample #${frame.sample} · t = ${fmt(frame.offset_s,1)} s of ${fmt(t.duration_s,1)} s`);
}
function scheduleNext() {
  const t=state.replay.timeline,next=state.replay.position+1;
  if(next>=t.frames.length){stopReplay();replayStatus('Recorded replay finished.');return;}
  const wait=(t.frames[next].offset_s-t.frames[state.replay.position].offset_s)*1000/Number($('#replay-speed').value);
  state.replay.timer=setTimeout(()=>{if(!state.replay.playing)return;showFrame(next);scheduleNext();},Math.max(0,wait));
}
async function loadTimeline() {
  if(state.replay.timeline)return true;
  const id=state.data.id,timeline=await busy('Preparing recorded replay…',()=>api(`/api/datasets/${id}/replay`));
  if(!timeline || state.data.id!==id)return false;
  if(!timeline.available){toast(timeline.reason,true);return false;}
  state.replay.timeline=timeline;state.replay.position=0;
  return true;
}
/** Play starts at the selected sample and follows the recorded order. */
async function toggleReplay() {
  if(state.replay.playing){
    stopReplay();showFrame(state.replay.position);
    return;
  }
  if(!await loadTimeline())return;
  // The recording can take a moment to load. Play may be pressed twice, or the screen left, before it arrives.
  if(state.replay.playing || !['review','correct'].includes(state.step))return;
  const frames=state.replay.timeline.frames,here=frames.findIndex(f=>f.index===state.selected);
  if(here>=0)state.replay.position=here;
  if(state.replay.position>=frames.length-1)state.replay.position=0;
  setPlaying(true);showFrame(state.replay.position);scheduleNext();
}
async function restartReplay() {
  if(!await loadTimeline())return;
  const playing=state.replay.playing;
  clearTimeout(state.replay.timer);
  showFrame(0);
  if(playing)scheduleNext();
}
async function uploadFiles(files,attachmentsOnly=false) {
  if(!files.length)return;
  if(!attachmentsOnly && unsaved() && !confirm('Open another file and discard pending changes?')) {
    $('#file-input').value='';
    return;
  }
  if(files.some(file=>file.size>50*1024*1024)){toast('Choose files smaller than 50 MB.',true);return;}
  await busy('Reading your files and extracting measurements…',async()=>{
    let measurement=null;const spectra=[];
    // Inspect CSV headers so several supplied files can be selected together.
    for(const file of files){
      const header=await file.slice(0,16384).text();
      const isSpectrum=/^(?:[^\r\n]*[,;\t])(?:ch_0|bin_0)(?:[,;\t])/.test(header);
      if(isSpectrum || attachmentsOnly)spectra.push(file);
      else {if(measurement)throw new Error('Choose one measurement file per acquisition. Spectrum CSVs can be included.');measurement=file;}
    }
    if(!measurement && (!state.data || !attachmentsOnly))throw new Error('Upload a measurement CSV or TFD first. Then attach matching spectrum CSVs.');
    const factor=$('#upload-gr-factor').value.trim();
    const factorQuery=factor && measurement && /\.csv$/i.test(measurement.name)?`&gr_factor=${encodeURIComponent(factor)}`:'';
    let dataset=measurement?await api(`/api/upload?filename=${encodeURIComponent(measurement.name)}${factorQuery}`,{method:'POST',body:measurement}):state.data;
    if(measurement){
      acceptDataset(dataset,true);
      $('#upload-gr-factor').value='';
      $('#csv-options').classList.remove('configured');
    }
    for(const file of spectra){
      dataset=await api(`/api/datasets/${dataset.id}/spectra?filename=${encodeURIComponent(file.name)}`,{method:'POST',body:file});
      acceptDataset(dataset,false);
    }
    if(attachmentsOnly)switchTab('spectrum');else switchStep('review');
    toast(measurement?'File extracted. Your data is ready for review.':'Spectrum files attached.');
  });
  $('#file-input').value='';$('#spectrum-input').value='';
}
async function download(kind,query='') {
  await busy('Preparing your download…',async()=>{
    const response=await fetch(`/api/datasets/${state.data.id}/export/${kind}${query}`);
    if(!response.ok){const error=await response.json();throw new Error(error.error || 'Download failed.');}
    const blob=await response.blob();
    const filename=response.headers.get('Content-Disposition')?.match(/filename="([^"]+)"/)?.[1] || `drillx.${kind}`;
    saveBlob(blob,filename);toast('Your download is ready.');
  });
}
function saveBlob(blob,filename) {
  const url=URL.createObjectURL(blob),link=document.createElement('a');
  link.href=url;link.download=filename;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),10000);
}
const interval=rows=>{const d=rows.map(r=>r.depth_m);return `${fmt(Math.min(...d))} to ${fmt(Math.max(...d))} m`;};
// Changes are what DrillX altered. Warnings are what the source file already contained.
const changedCells=()=>(state.data.changes||[]).filter(c=>curves.some(curve=>curve.key===c.field)).length;
const originalWarnings=()=>(state.data.issues||[]).length;
function summaryPairs() {
  const d=state.data;
  return [['Hole / run',`${d.metadata.hole_id} / ${d.metadata.run_id}`],['Measurements',d.raw.length],
    ['Original depth',interval(d.raw)],['Processed depth',interval(d.processed)],['Depth shift',`${fmt(d.options.depth_shift)} m`],
    ['Smoothing',d.options.smooth_m?`${fmt(d.options.smooth_m)} m`:'None'],['Despike',d.options.despike?`Hampel preview · ${(d.approvals||[]).length} approved`:'Off'],
    ['Manual corrections',d.edits.length],['Changed curve cells',changedCells()],['Original warnings',originalWarnings()],
    ['GR check',d.checks?.gr_consistency?.status==='run'?`factor ${d.checks.gr_consistency.factor}`:'skipped'],['Saved revision',d.history.length]];
}
function renderResult() {
  const d=state.data,m=d.metadata,changed=changedCells(),warned=originalWarnings(),field=m.data_origin==='field';
  $('#report-run').textContent=`${m.hole_id} / ${m.run_id}`;
  $('#report-revision').textContent=`Revision ${d.history.length}`;
  $('#result-subtitle').textContent=`${m.filename} · ${d.processed.length} measurements · ${$('#data-origin').textContent}`;
  $('#report-facts').innerHTML=[['Original depth',interval(d.raw),'As recorded'],['Processed depth',interval(d.processed),d.options.depth_shift?`Shifted by ${fmt(d.options.depth_shift)} m`:'No depth shift'],
    ['Changed curve cells',changed,changed?'Made in DrillX, listed in changes.csv':'No value differs from the source'],['Original warnings',warned,warned?'Found in the source, listed in validation_issues.csv':'None found in the source']]
    .map(([k,v,note])=>`<div><dt>${k}</dt><dd><strong>${esc(v)}</strong><small>${esc(note)}</small></dd></div>`).join('');
  $('#share-note').innerHTML=field?'<strong>Contains original field data.</strong> The ZIP includes your source acquisition file. Check that you may share it before you send it.'
    :`<strong>Contains your original input files.</strong> ${esc($('#data-origin').textContent)}. Check that you may share them before you send the ZIP.`;
  const files=[['corrected_measurements.csv',`${d.processed.length} samples after processing`],['original_measurements.csv',`${d.raw.length} samples as recorded`],
    ['changes.csv',`${(d.changes||[]).length} changed value${(d.changes||[]).length===1?'':'s'}`],['validation_issues.csv',`${warned} original warning${warned===1?'':'s'}`],['processing_history.json','Settings, edits and revisions']];
  for(const [kind,name] of [['spectra','raw_spectra.csv'],['stabilized','stabilized_spectra.csv']]){const n=d[kind].filter(Boolean).length;if(n)files.push([name,`${n} of ${d.raw.length} samples have a spectrum`]);}
  files.push(['source/','Original input files, unmodified'],['README.txt','Units and limits']);
  $('#zip-files').innerHTML=files.map(([name,note])=>`<li><code>${name}</code><span>${esc(note)}</span></li>`).join('');
  $('#report-warnings').innerHTML=m.warnings.map(w=>`<li>${esc(w)}</li>`).join('');
  $('#result-summary').innerHTML=summaryPairs().map(([k,v])=>`<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('');
  const spectrum=exportSpectrum(d),raw=$('[data-export="spectra"]');
  raw.disabled=spectrum.kind!=='spectra';
  raw.querySelector('small').textContent=raw.disabled?'This run has no raw spectra':'CSV, unmodified channel counts';
  $('[data-export="png"] strong').textContent=spectrum.kind?'Log and spectrum image':'Log image';
  $('[data-export="png"] small').textContent=spectrum.kind?'PNG, four tracks and heat map':'PNG, four tracks. Spectral data not available';
  $('#xyz-error').textContent='';
  for(const [input] of collarFields())input.removeAttribute('aria-invalid');
  renderXyzExample();
}
const collarFields=()=>[[$('#collar-x'),'Collar X'],[$('#collar-y'),'Collar Y'],[$('#collar-z'),'Collar elevation']];
/** Work the formula through for the sample selected in Review. */
function renderXyzExample() {
  const row=rowAt(state.selected),input=$('#collar-z'),ready=input.value!=='' && input.validity.valid;
  $('#xyz-example').textContent=ready?`Sample #${row.sample}: ${fmt(Number(input.value))} − ${fmt(row.depth_m)} = ${fmt(Number(input.value)-row.depth_m)} m`:`Enter an elevation to see Z for sample #${row.sample} at ${fmt(row.depth_m)} m.`;
}
function checkCollar() {
  const missing=collarFields().filter(([input])=>{const bad=input.value.trim()===''||!input.validity.valid;if(bad)input.setAttribute('aria-invalid','true');else input.removeAttribute('aria-invalid');return bad;});
  const names=missing.map(([,name])=>name);
  $('#xyz-error').textContent=names.length?`Enter ${names.length>1?`${names.slice(0,-1).join(', ')} and ${names.at(-1)}`:names[0]} as a number in metres. XYZ needs all three collar coordinates.`:'';
  missing[0]?.[0].focus();
  return !names.length;
}
/** The spectrum part of the PNG and the printed report. `canvas` is null when the run has no spectra. */
function exportHeatmap() {
  const spectrum=exportSpectrum(state.data);
  if(!spectrum.kind)return {...spectrum,canvas:null};
  const canvas=document.createElement('canvas');canvas.width=1400;canvas.height=420;
  paintHeatmap(canvas.getContext('2d'),1400,420,{values:spectrum.values,rows:state.data.processed,order:state.sorted,bounds:depthBounds()});
  return {...spectrum,canvas};
}
async function pngExport() {
  await busy('Rendering your log and spectrum…',async()=>{
    const svg=svgTracks(),url=URL.createObjectURL(new Blob([svg],{type:'image/svg+xml'}));
    try{
      const image=new Image();await new Promise((resolve,reject)=>{image.onload=resolve;image.onerror=()=>reject(new Error('The chart image could not be rendered.'));image.src=url;});
      const canvas=document.createElement('canvas');canvas.width=1800;canvas.height=2160;
      const ctx=canvas.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,1800,2160);
      ctx.fillStyle='#203b3c';ctx.font='38px Arial';ctx.fillText(`DrillX · ${state.data.metadata.hole_id} / ${state.data.metadata.run_id}`,70,70);
      ctx.fillStyle='#7c8f74';ctx.font='20px Arial';ctx.fillText(`${state.data.raw.length} measurements · Revision ${state.data.history.length} · Depth in metres`,70,111);
      ctx.drawImage(image,30,145,1740,1373);
      const heat=exportHeatmap();ctx.fillStyle='#203b3c';ctx.font='26px Arial';ctx.fillText(heat.title,70,1590);
      ctx.font='18px Arial';
      if(heat.canvas){
        ctx.drawImage(heat.canvas,120,1630,1600,330);
        ctx.fillStyle='#5f6f5a';ctx.fillText(`Depth increases downward · ${heat.kind==='spectra'?'raw channel':'stabilized bin'} index → · log intensity`,120,1990);
        ctx.fillStyle='#203b3c';ctx.fillText(heat.note,120,2016);
      }else{ctx.fillStyle='#3c4a4b';ctx.fillText(heat.note,70,1626);}
      ctx.fillStyle='#7c8f74';
      ctx.fillText('GR and TFD interpretation require validation against acquisition software.',70,2055);
      ctx.fillText(`Dashed: original readings. Solid: processed.${heat.canvas?' Spectrum values are unchanged.':''}`,70,2090);
      const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
      if(!blob)throw new Error('Image generation failed.');
      saveBlob(blob,`${state.data.metadata.hole_id.replace(/[^a-z0-9_-]/gi,'_')}_log.png`);
    }finally{URL.revokeObjectURL(url);}
  });
}
function preparePrint() {
  const heat=exportHeatmap();
  $('#print-report').innerHTML=`<div class="eyebrow">DRILLX · SPECTRAL GAMMA</div><h1>${esc(state.data.metadata.hole_id)} / ${esc(state.data.metadata.run_id)}</h1><p>Source: ${esc(state.data.metadata.filename)} · ${state.data.raw.length} measurements · Revision ${state.data.history.length}</p>${svgTracks()}<p>Depth increases downward. Solid: processed. Dashed: original. K (%), U (ppm), Th (ppm), GR (API, candidate).</p><div class="print-spectrum"><h2>${heat.title}</h2>${heat.canvas?`<p>Depth increases downward. ${heat.kind==='spectra'?'Raw channel':'Stabilized bin'} index increases to the right. Log intensity. Spectrum values are unchanged.</p><img src="${heat.canvas.toDataURL()}" alt="${heat.title} by depth">`:''}${heat.note?`<p>${esc(heat.note)}</p>`:''}<h2>Processing summary</h2><dl>${summaryPairs().map(([k,v])=>`<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('')}</dl><div class="print-notes">${state.data.metadata.warnings.map(w=>`<p>${esc(w)}</p>`).join('')}</div></div>`;
}
renderIcons();
const samplePreview=initPreview(api);
const tracks=createTracks($('#track-chart'),curves,{pick:pickDepth,step:move});
const spectraView=createSpectra($('#spectra-view'),{pick:pickDepth,step:move});
// On phones the Review details live in a drawer under the selected-value bar.
const correct=createCorrect({state,curves,api,esc,toast,settings:optionsFromForm,settingChanges,changed:({approved}={})=>{
  if(approved)$('#despike').checked=true;
  markDirty();
},formReady:()=>$('#processing-form').checkValidity()});
const phone=matchMedia('(max-width: 820px)');
function placeSelection() {
  const drawer=$('#selection-drawer'),home=phone.matches && state.step==='review'?drawer:$('#selection-card');
  if(home!==drawer && drawer.open)drawer.close();
  if($('#selection-body').parentElement!==home)home.append($('#selection-body'));
}
placeSelection();
$('#home').addEventListener('click',()=>switchStep('upload'));
$('#resume').addEventListener('click',()=>switchStep('review'));
$('#csv-options').addEventListener('click',()=>$('#csv-dialog').showModal());
$('#csv-dialog').addEventListener('close',()=>{
  const input=$('#upload-gr-factor');
  if (!input.validity.valid) input.value='';
  $('#csv-options').classList.toggle('configured',Boolean(input.value));
});
$$('[data-step]').forEach(el=>el.addEventListener('click',async()=>{
  if(el.dataset.step==='export' && unsaved() && !await applyCorrections())return;
  switchStep(el.dataset.step);
}));
$$('[data-tab]').forEach(el=>el.addEventListener('click',()=>switchTab(el.dataset.tab)));
$('#workspace-nav').addEventListener('click',()=>switchStep(state.data?'review':'upload'));
$('#new-file').addEventListener('click',()=>switchStep('upload'));
$('#browse-button').addEventListener('click',()=>$('#file-input').click());
$('#file-input').addEventListener('change',e=>uploadFiles([...e.target.files]));
$('#attach-button').addEventListener('click',()=>{
  if(unsaved()){toast('Apply pending corrections before attaching spectra.',true);return;}
  $('#spectrum-input').click();
});
$('#spectrum-input').addEventListener('change',e=>uploadFiles([...e.target.files],true));
$('#load-sample').addEventListener('click',()=>busy('Extracting the S5 acquisition and spectra…',async()=>{
  if(unsaved() && !confirm('Open the sample and discard pending changes?'))return;
  const chosen=samplePreview.selected;
  acceptDataset(await api('/api/sample',{method:'POST'}),true,chosen);
  toast('S5 loaded. Select a depth to start exploring.');
}));
for(const event of ['dragenter','dragover'])$('#dropzone').addEventListener(event,e=>{e.preventDefault();$('#dropzone').classList.add('dragging');});
for(const event of ['dragleave','drop'])$('#dropzone').addEventListener(event,e=>{e.preventDefault();if(event==='drop'||!e.currentTarget.contains(e.relatedTarget))$('#dropzone').classList.remove('dragging');});
$('#dropzone').addEventListener('drop',e=>uploadFiles([...e.dataTransfer.files]));
$('#guide-button').addEventListener('click',()=>$('#guide-dialog').showModal());
$$('.close-dialog').forEach(el=>el.addEventListener('click',()=>el.closest('dialog').close()));
$('#depth-slider').addEventListener('input',e=>select(state.sorted[Number(e.target.value)]));
$('#depth-slider').addEventListener('keydown',e=>{const samples=depthKey(e);if(samples){e.preventDefault();move(samples);}});
$('#step-up').addEventListener('click',()=>move(-1));
$('#step-down').addEventListener('click',()=>move(1));
$('#next-flag').addEventListener('click',nextFlag);
$('#selected-bar').addEventListener('click',()=>$('#selection-drawer').showModal());
$('#selection-drawer').addEventListener('click',e=>{if(e.target===e.currentTarget)e.currentTarget.close();});
phone.addEventListener('change',()=>{placeSelection();if(state.data)showSelection();});
// The frame fills the window below the header, which can take one or two lines.
const fit=new ResizeObserver(()=>{
  if(state.step==='review')document.body.style.setProperty('--top',`${Math.round($('.workspace-grid').getBoundingClientRect().top+scrollY)}px`);
  drawLead();
});
fit.observe($('.log-header'));fit.observe($('.workspace-grid'));
addEventListener('scroll',drawLead,{passive:true});
for(const list of ['#table-scroll','#review-panel'])$(list).addEventListener('scroll',drawLead,{passive:true});
$('#spectrum-kind').addEventListener('change',renderSpectrum);
$('#show-errors').addEventListener('change',renderCharts);
$('#stats').addEventListener('click', e=>{
  if (!e.target.closest('button')) return;
  if(state.step==='correct'){correct.openList('warnings');return;}
  switchTab('review');
  const tab=$('[data-tab="review"]');
  tab.focus({preventScroll:true});
  tab.scrollIntoView({block:'start'});
});
$('#flagged-only').addEventListener('change',()=>{state.page=0;renderTable();followTable(true);drawLead();});
$('#previous-page').addEventListener('click',()=>turnPage(-1));
$('#next-page').addEventListener('click',()=>turnPage(1));
function turnPage(by){state.page+=by;renderTable();$('#table-scroll').scrollTop=0;drawLead();}
function tableSelect(e){const row=e.target.closest('tr[data-index]');if(row)select(Number(row.dataset.index));}
$('#table-body').addEventListener('click',tableSelect);
$('#table-body').addEventListener('keydown',e=>{
  const row=e.target.closest('tr[data-index]'),samples=depthKey(e);
  if(!row)return;
  if(e.key==='Enter'||e.key===' '){e.preventDefault();tableSelect(e);return;}
  if(!samples || /Left|Right/.test(e.key))return;
  e.preventDefault();
  const rows=tableRows(),at=rows.indexOf(Number(row.dataset.index));
  select(rows[Math.max(0,Math.min(rows.length-1,at+samples))]);
  $('#table-body tr.selected')?.focus({preventScroll:true});
});
$('#processing-form').addEventListener('input',markDirty);
$('#processing-form').addEventListener('change',markDirty);
$('#processing-form').addEventListener('submit',async e=>{e.preventDefault();await applyCorrections();});
$('#reset-button').addEventListener('click',()=>applyCorrections(true));
$('#despike').addEventListener('change',()=>{
  if($('#despike').checked || !state.approvals.length)return;
  const count=state.approvals.length;state.approvals=[];
  toast(`${count===1?'The chosen replacement was':`${count} chosen replacements were`} taken out. Apply corrections to save this, or turn the switch on and choose again.`);
  markDirty();correct.render();
});
$('#open-spikes').addEventListener('click',()=>{openCorrect(state.selected);correct.openList('spikes');});
$('#reset-applied').addEventListener('click',()=>applyCorrections(true));
$('#discard-draft').addEventListener('click',()=>{
  state.edits=state.data.edits.map(edit=>({...edit}));
  state.approvals=(state.data.approvals||[]).map(a=>({sample:a.sample,field:a.field,value:a.value}));
  fillSettings();correct.load();renderDirty();
  toast('Pending changes discarded. The saved revision is unchanged.');
});
function issueSelect(e){
  const open=e.target.closest('[data-decide]');
  if(open){openCorrect(Number(open.dataset.decide),open.dataset.field);return;}
  const row=e.target.closest('tr[data-index]');if(row && row.dataset.index!=='')select(Number(row.dataset.index));
}
$('#issues-body').addEventListener('click',issueSelect);
$('#issues-body').addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ') && e.target.matches('tr')){e.preventDefault();issueSelect(e);}});
$('#replay-play').addEventListener('click',toggleReplay);
$('#replay-restart').addEventListener('click',restartReplay);
$('#replay-speed').addEventListener('change',()=>{if(state.replay.playing){clearTimeout(state.replay.timer);scheduleNext();}});
$('#test-mode-button').addEventListener('click',openTestMode);
$('#test-form').addEventListener('submit',runTest);
$('#test-source').addEventListener('change',()=>resetTestReport());
for(const part of ['#test-types','#test-rate','#test-seed'])$(part).addEventListener('input',()=>{rateNote();resetTestReport();});
$('#test-clear').addEventListener('click',()=>{$$('#test-types input').forEach(el=>el.checked=false);resetTestReport();});
$('#edit-sample').addEventListener('click',()=>openCorrect(state.selected));
$('#generate-button').addEventListener('click',async()=>{if(unsaved() && !await applyCorrections())return;switchStep('export');});
$('#back-to-review').addEventListener('click',()=>switchStep('review'));
$('#download-bundle').addEventListener('click',()=>download('zip'));
$$('[data-export]').forEach(el=>el.addEventListener('click',()=>{
  const kind=el.dataset.export;
  if(kind==='png')return pngExport();
  if(kind==='pdf'){preparePrint();window.print();return;}
  download(kind);
}));
$('#xyz-form').addEventListener('input',e=>{e.target.removeAttribute('aria-invalid');renderXyzExample();if($('#xyz-error').textContent && collarFields().every(([input])=>input.value!==''))$('#xyz-error').textContent='';});
$('#xyz-form').addEventListener('submit',e=>{e.preventDefault();if(!checkCollar())return;const q=new URLSearchParams({x:$('#collar-x').value,y:$('#collar-y').value,z:$('#collar-z').value});download('xyz','?'+q);});
window.addEventListener('beforeprint',()=>{if(state.data)preparePrint();});
window.addEventListener('beforeunload',e=>{if(unsaved()){e.preventDefault();e.returnValue='';}});
async function openTestMode() {
  if(!$('#test-types').children.length){
    const result=await busy('Loading error types…',()=>api('/api/test-mode/types'));
    if(!result)return;
    testLabels=result.types;
    $('#test-types').innerHTML=groupTypes(testLabels).map(group=>`<p>${esc(group.title)}</p>`+group.items.map(item=>`<label class="check-label"><input type="checkbox" value="${esc(item.key)}" ${['spike','text_value','time_reversal','frozen_signal'].includes(item.key)?'checked':''}><span>${esc(item.label)}${item.needs?`<small>${esc(item.needs)}</small>`:''}</span></label>`).join('')).join('');
    resetTestReport();
  }
  syncTestSource();rateNote();
  $('#test-dialog').showModal();
}
let testLabels={};
function rateNote() {
  const rate=Number($('#test-rate').value);
  $('#test-rate-note').textContent=rate>0 && rate<=.5?`About ${fmt(rate*100,rate<.01?1:0)}% of the rows, per type`:'Above 0, at most 0.5';
}
/** Empties the report. A score never outlives the settings it was measured with. */
function resetTestReport(message='') {
  testRun++;
  $('#test-report').innerHTML=message?`<p class="test-progress">${esc(message)}</p>`:'<p class="trial-idle">Choose what to plant and run the test. The planted errors then appear next to what the detector reported.</p>';
  $('#test-status').textContent='';
  $('#test-report').removeAttribute('aria-busy');
  $$('#test-form button,#test-form input,#test-form select').forEach(el=>el.disabled=false);
  syncTestSource();
}
function syncTestSource() {
  const current=$('#test-source').querySelector('[value="current"]');
  current.disabled=!state.data || state.data.metadata.format!=='CSV';
  if(current.disabled && $('#test-source').value==='current')$('#test-source').value='synthetic';
}
/** Brings the report or the reason for its absence into view, and hands over the keyboard. */
function showTestReport(target,status) {
  $('#test-status').textContent=status;
  if(!$('#test-dialog').open)return;
  if(!document.activeElement || document.activeElement===document.body || document.activeElement===$('#test-dialog'))target.focus({preventScroll:true});
  if($('.trial-result').getBoundingClientRect().top>innerHeight*.6)$('.trial-result').scrollIntoView({block:'start'});
}
async function runTest(e) {
  e.preventDefault();
  const types=$$('#test-types input:checked').map(el=>el.value);
  if(!types.length){resetTestReport();$('#test-report').innerHTML='<p class="test-error" role="alert">Choose at least one error type.</p>';return;}
  const source=$('#test-source').value==='current'&&state.data?state.data.id:'synthetic';
  const body=JSON.stringify({source,types,rate:Number($('#test-rate').value),seed:Number($('#test-seed').value)});
  resetTestReport('Planting errors in a copy and running the checks…');  // clears the previous score now
  const run=testRun, controls=$$('#test-form button,#test-form input,#test-form select');
  controls.forEach(el=>{if(!el.classList.contains('close-dialog'))el.disabled=true;});
  $('#test-report').setAttribute('aria-busy','true');
  let shown=null,status='';
  try {
    const result=await api('/api/test-mode',{method:'POST',headers:{'Content-Type':'application/json'},body});
    if(run!==testRun)return;  // a newer run or a dataset change superseded this response
    $('#test-report').innerHTML=trialReport(result,{esc,labels:testLabels});
    shown=$('#test-report h3');status=`Test finished. ${$('#test-report .trial-answer').textContent}`;
  } catch(error) {
    if(run!==testRun)return;
    $('#test-report').innerHTML=`<p class="test-error" role="alert">The test run failed: ${esc(error.message)} No score is shown for this run. Change the settings or run it again.</p>`;
    shown=$('#test-run');
  } finally {
    if(run===testRun){
      $('#test-report').removeAttribute('aria-busy');
      controls.forEach(el=>el.disabled=false);
      syncTestSource();
      if(shown)showTestReport(shown,status);
    }
  }
}
async function restore() {
  let id;try{id=localStorage.getItem('drillx-dataset');}catch{}
  if(!id)return;
  const data=await busy('Opening your saved workspace…',()=>api(`/api/datasets/${id}`));
  if(data){acceptDataset(data,true);toast('Your saved dataset has been restored.');}
  else{try{localStorage.removeItem('drillx-dataset');}catch{}}
}
restore();
