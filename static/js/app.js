const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const curves = [
  {key:'GR_API', name:'Gamma ray', short:'GR', unit:'API*', color:'#9b874c'},
  {key:'K_pct', name:'Potassium', short:'K', unit:'%', color:'#578bad'},
  {key:'U_ppm', name:'Uranium', short:'U', unit:'ppm', color:'#5a9269'},
  {key:'Th_ppm', name:'Thorium', short:'Th', unit:'ppm', color:'#c37c64'},
];
const state = {data:null, selected:0, tab:'tracks', step:'upload', dirty:false, edits:[], approvals:[], suggestions:[], page:0, sorted:[],
  replay:{timeline:null, position:0, timer:null, playing:false}, testDatasetId:null};
let testRun=0;  // increases on every test run or dataset change; older responses are ignored
const icons = {
  upload:'<path d="M12 16V3m-5 5 5-5 5 5M4 15v5a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-5"/>',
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
const fmt = (value, places=2) => value == null ? '—' : Number(value).toLocaleString('en-US',{minimumFractionDigits:places,maximumFractionDigits:places});
const present = value => typeof value === 'number' && Number.isFinite(value);
let toastTimer;
function toast(message, error=false) {
  $('#toast').textContent=message;
  $('#toast').className=error?'error':'';
  $('#toast').hidden=false;
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>$('#toast').hidden=true,error?9000:4500);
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
  state.step=step;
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
  if(step==='correct') $('.corrections-card').classList.add('highlighted');
  if(scroll) window.scrollTo({top:0,behavior:'smooth'});
}
function acceptDataset(data, initial=false) {
  const selectedSample=state.data?.raw[state.selected]?.sample;
  state.data=data;
  state.edits=data.edits.map(edit=>({...edit}));
  state.approvals=(data.approvals||[]).map(a=>({sample:a.sample,field:a.field}));
  state.suggestions=[];
  stopReplay(true);
  if(data.id!==state.testDatasetId){state.testDatasetId=data.id;resetTestReport();}  // never show another dataset's score
  state.dirty=false;
  state.sorted=data.processed.map((_,i)=>i).sort((a,b)=>data.processed[a].depth_m-data.processed[b].depth_m);
  state.selected=initial ? state.sorted[0] : Math.max(0,data.raw.findIndex(r=>r.sample===selectedSample));
  state.page=0;
  try {localStorage.setItem('drillx-dataset',data.id);} catch {}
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
  $('#dataset-name').textContent=data.metadata.filename;
  $('#dataset-subtitle').textContent=`${data.metadata.hole_id} / ${data.metadata.run_id} · ${data.metadata.tool} · ${data.metadata.format}`;
  const origin=data.metadata.data_origin||'unknown';
  $('#data-origin').textContent=origin==='field'?'Field acquisition':origin==='unknown'?'Origin not declared':origin==='mixed'?'Mixed origin':`${origin[0].toUpperCase()}${origin.slice(1)} data — not field measurements`;
  $('#data-origin').className='badge origin-badge '+(origin==='field'?'green':origin==='unknown'?'neutral':'amber');
  $('#data-origin').title=`Data origin: ${origin} (${data.metadata.data_origin_source||'not declared'})`;
  $('#revision-label').textContent=`Revision ${data.history.length}`;
  $('#depth-slider').max=data.raw.length-1;
  $('#source-notes').innerHTML=data.metadata.warnings.map(w=>`<li>${esc(w)}</li>`).join('');
  renderStats(); renderSelected(); renderCharts(); renderTable(); renderReview(); renderDirty();
  $$('.step').forEach(el=>el.disabled=false);
  if(initial) switchStep('review');
}
function renderStats() {
  const data=state.data, depths=data.processed.map(r=>r.depth_m);
  const depthSpan=Math.max(...depths)-Math.min(...depths);
  const flagged=data.processed.filter(r=>r.qc_flags.length).length;
  const spectra=data.spectra.filter(Boolean).length;
  const spacing=state.sorted.slice(1).map((i,p)=>data.processed[i].depth_m-data.processed[state.sorted[p]].depth_m).sort((a,b)=>a-b);
  const median=spacing.length?spacing[Math.floor(spacing.length/2)]:0;
  $('#stats').innerHTML=`<div class="stat"><span>Total measurements</span><strong>${data.raw.length.toLocaleString()}</strong><small>All acquisition records retained</small></div>
    <div class="stat"><span>Logged interval</span><strong>${fmt(depthSpan)}<small>m</small></strong><small>${fmt(Math.min(...depths))} – ${fmt(Math.max(...depths))} m depth</small></div>
    <div class="stat"><span>Median depth step</span><strong>${fmt(median*100,1)}<small>cm</small></strong><small>${spectra} available raw spectra</small></div>
    <div class="stat ${flagged?'warning':''}"><span>Measurements to review</span><strong>${flagged}<small>/ ${data.raw.length}</small></strong><small>${flagged?'Missing, negative or threshold flags':'No current quality flags'}</small></div>`;
}
function renderSelected() {
  const row=state.data.processed[state.selected];
  $('#selected-id').textContent=`#${row.sample}`;
  $('#selected-depth').textContent=fmt(row.depth_m);
  $('#depth-slider').value=state.sorted.indexOf(state.selected);
  $('#selected-curves').innerHTML=curves.map(c=>`<div class="selected-curve"><span><i class="curve-dot" style="background:${c.color}"></i>${esc(c.name)}</span><strong>${fmt(row[c.key])}<small>${c.unit}</small></strong></div>`).join('');
  const original=row.original_flags||row.qc_flags;
  $('#selected-qc').textContent=original.length?`Original flags: ${original.join(' · ')}`:'No quality flags at this depth';
  $('#selected-qc').className='qc-status'+(original.length?' warning':'');
  const status=row.status?curves.map(c=>`${c.short}: ${row.status[c.key]}`).join(' · '):'';
  $('#sample-detail').textContent=`Live time: ${fmt(row.live_s,3)} s · Counts: ${fmt(row.counts,0)} · Chi²: ${fmt(row.chi2)}${status?` · Current status — ${status}`:''}${row.manual?` · Manually corrected: ${(row.manual_fields||[]).join(', ')}`:''}`;
  $('#viewer-foot-text').textContent=`${state.data.processed.length} measurements · ${state.data.metadata.hole_id} / ${state.data.metadata.run_id}`;
}
function select(index) {
  if(index<0 || index>=state.data.raw.length) return;
  state.selected=index;
  renderSelected(); renderCharts();
  $$('#table-body tr').forEach(el=>el.classList.toggle('selected',Number(el.dataset.index)===index));
}
function nice(value) {
  if(value<=0)return 1;
  const p=10**Math.floor(Math.log10(value)),v=value/p;
  return (v<=1?1:v<=2?2:v<=2.5?2.5:v<=5?5:10)*p;
}
function depthBounds() {
  const depths=[...state.data.raw,...state.data.processed].map(r=>r.depth_m);
  const min=Math.min(...depths),max=Math.max(...depths),step=nice((max-min || 1)/6);
  return {min:Math.floor(min/step)*step,max:Math.ceil((max===min?max+1:max)/step)*step,step};
}
const chartLayout={width:900,height:710,left:62,top:68,bottom:675};
function svgTracks(forExport=false) {
  const {width:W,height:H,left:L,top:T,bottom:B}=chartLayout;
  const tw=(W-L-18)/4, bounds=depthBounds(), y=d=>T+(d-bounds.min)/(bounds.max-bounds.min)*(B-T);
  const selected=state.data.processed[state.selected];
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
    content+=`<defs><clipPath id="${clip}"><rect x="${left}" y="${T}" width="${right-left}" height="${B-T}"/></clipPath></defs><rect x="${left}" y="6" width="${right-left}" height="50" rx="3" fill="${curve.color}0c"/><circle cx="${left+13}" cy="20" r="3" fill="${curve.color}"/><text x="${left+23}" y="24" font-size="12" font-weight="600" fill="${curve.color}">${curve.name}</text><text x="${left+13}" y="43" font-size="10" fill="#8d9c81">${min}</text><text x="${right-10}" y="43" text-anchor="end" font-size="10" fill="#8d9c81">${high} ${curve.unit}</text>`;
    for(let k=0;k<=4;k++)content+=`<line x1="${left+(right-left)*k/4}" y1="${T}" x2="${left+(right-left)*k/4}" y2="${B}" stroke="#f0f3eb"/>`;
    if($('#show-errors').checked && j>0){
      const groups=[];let group=[];
      for(const r of raw){if(present(r[curve.key])&&present(r[curve.key+'_err']))group.push(r);else{if(group.length)groups.push(group);group=[];}}if(group.length)groups.push(group);
      for(const g of groups){const pts=[...g.map(r=>`${x(r[curve.key]+r[curve.key+'_err'])},${y(r.depth_m)}`),...g.slice().reverse().map(r=>`${x(r[curve.key]-r[curve.key+'_err'])},${y(r.depth_m)}`)].join(' ');content+=`<polygon points="${pts}" fill="${curve.color}" opacity=".10" clip-path="url(#${clip})"/>`;}
    }
    content+=`<path d="${path(raw)}" fill="none" stroke="#a7b2a0" stroke-width="1.2" stroke-dasharray="3 3" clip-path="url(#${clip})"/><path d="${path(processed)}" fill="none" stroke="${curve.color}" stroke-width="1.8" stroke-linejoin="round" clip-path="url(#${clip})"/>`;
    if(!values.length)content+=`<text x="${(left+right)/2}" y="${(T+B)/2}" text-anchor="middle" font-size="12" fill="#a0ab96">No data</text>`;
    if(!forExport && present(selected[curve.key]))content+=`<circle cx="${x(selected[curve.key])}" cy="${y(selected.depth_m)}" r="4" fill="${curve.color}" stroke="white" stroke-width="1.5"/>`;
  });
  if(!forExport)content+=`<line x1="${L}" y1="${y(selected.depth_m)}" x2="${W-18}" y2="${y(selected.depth_m)}" stroke="#447859" stroke-dasharray="5 4" opacity=".6"/><rect x="3" y="${y(selected.depth_m)-10}" width="48" height="20" rx="3" fill="#2b6c55"/><text x="27" y="${y(selected.depth_m)+4}" text-anchor="middle" font-size="10" fill="white">${fmt(selected.depth_m)}</text>`;
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" font-family="Arial, sans-serif" role="img" aria-label="Gamma ray, potassium, uranium and thorium curves by depth">${content}</svg>`;
}
function renderCharts() {
  $('#track-chart').innerHTML=svgTracks();
  if(state.tab==='spectrum')renderSpectrum();
}
function nearestDepth(depth) {
  let best=0,distance=Infinity;
  state.data.processed.forEach((row,i)=>{const delta=Math.abs(row.depth_m-depth);if(delta<distance){distance=delta;best=i;}});
  return best;
}
function heatColor(value) {
  const stops=[[22,44,57],[50,120,123],[128,178,154],[216,215,133],[244,223,176]];
  const t=Math.min(3.99999,Math.max(0,value)*4),i=Math.floor(t),f=t-i;
  return stops[i].map((c,k)=>Math.round(c+(stops[i+1][k]-c)*f));
}
function drawHeatmap(canvas,kind,selection=true) {
  const spectra=state.data[kind],available=spectra.filter(Boolean),ctx=canvas.getContext('2d');
  const W=canvas.width,H=canvas.height;
  ctx.fillStyle='#162c39';ctx.fillRect(0,0,W,H);
  if(!available.length){ctx.fillStyle='#c2d2c4';ctx.font='16px Arial';ctx.textAlign='center';ctx.fillText('Attach a matching spectrum CSV to view this panel.',W/2,H/2);return;}
  const bins=available[0].length,bounds=depthBounds();
  let max=1;for(const row of available)for(const value of row)max=Math.max(max,value);
  const logMax=Math.log1p(max),y=d=>(d-bounds.min)/(bounds.max-bounds.min)*H;
  state.sorted.forEach((index,p)=>{
    const row=spectra[index];if(!row)return;
    const d=state.data.processed[index].depth_m;
    const prev=p?state.data.processed[state.sorted[p-1]].depth_m:d-(state.sorted.length>1?state.data.processed[state.sorted[1]].depth_m-d:.05);
    const next=p<state.sorted.length-1?state.data.processed[state.sorted[p+1]].depth_m:d+(d-prev || .05);
    const top=y((prev+d)/2),bottom=y((d+next)/2);
    row.forEach((v,j)=>{const c=heatColor(Math.log1p(v)/logMax);ctx.fillStyle=`rgb(${c.join(',')})`;ctx.fillRect(j/bins*W,top,Math.ceil(W/bins),Math.max(1,bottom-top));});
  });
  if(selection){const selected=state.data.processed[state.selected];ctx.strokeStyle='#fff';ctx.lineWidth=1.5;ctx.setLineDash([6,4]);ctx.beginPath();ctx.moveTo(0,y(selected.depth_m));ctx.lineTo(W,y(selected.depth_m));ctx.stroke();ctx.setLineDash([]);}
}
function renderSpectrum() {
  const kind=$('#spectrum-kind').value,row=state.data[kind][state.selected],available=state.data[kind].filter(Boolean);
  $('#spectrum-caption').textContent=`${available.length} / ${state.data.raw.length} available spectra`;
  const meta=state.data.metadata;
  $('#energy-label').textContent=kind==='stabilized' && present(meta.energy_step_keV)?`Bin index → · file declares ${meta.energy_step_keV} keV/bin (unverified)`:'Channel / bin index →';
  drawHeatmap($('#heatmap'),kind);
  $('#single-spectrum-title').textContent=`Spectrum at ${fmt(state.data.processed[state.selected].depth_m)} m · sample #${state.data.raw[state.selected].sample}`;
  if(!row){$('#single-spectrum').innerHTML='<p class="chart-note">No spectrum was recorded for this measurement.</p>';return;}
  const max=nice(Math.max(1,...row)),W=900,H=180,L=48,R=880,T=14,B=146;
  let chart=`<rect width="900" height="180" fill="white"/>`;
  for(let i=0;i<=2;i++){const y=B-(B-T)*i/2;chart+=`<line x1="${L}" y1="${y}" x2="${R}" y2="${y}" stroke="#edf1e8"/><text x="${L-10}" y="${y+4}" text-anchor="end" fill="#94a088" font-size="10">${fmt(max*i/2,0)}</text>`;}
  const points=row.map((v,i)=>`${L+i/(row.length-1||1)*(R-L)},${B-v/max*(B-T)}`).join(' ');
  chart+=`<polygon points="${L},${B} ${points} ${R},${B}" fill="#e2efe1"/><polyline points="${points}" fill="none" stroke="#648e63" stroke-width="1.3"/><text x="${L}" y="170" font-size="10" fill="#93a087">0</text><text x="${R}" y="170" text-anchor="end" font-size="10" fill="#93a087">${row.length-1}</text><text x="${(L+R)/2}" y="170" text-anchor="middle" font-size="10" fill="#93a087">${kind==='spectra'?'Channel counts':'cps per bin'} · channel / bin index</text>`;
  $('#single-spectrum').innerHTML=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" font-family="Arial, sans-serif" role="img" aria-label="Selected measurement spectrum">${chart}</svg>`;
}
function renderTable() {
  const rows=state.sorted.filter(i=>!$('#flagged-only').checked || state.data.processed[i].qc_flags.length);
  const pages=Math.max(1,Math.ceil(rows.length/25));state.page=Math.min(state.page,pages-1);
  $('#table-count').textContent=`${rows.length} measurements`;
  $('#table-body').innerHTML=rows.slice(state.page*25,(state.page+1)*25).map(i=>{
    const r=state.data.processed[i];
    return `<tr data-index="${i}" class="${i===state.selected?'selected':''}" tabindex="0" aria-label="Inspect sample ${r.sample}, depth ${fmt(r.depth_m)} metres"><td>#${r.sample}</td><td>${fmt(r.depth_m)}</td>${curves.map(c=>`<td class="cell-${esc(r.status?.[c.key]||'ok')}">${fmt(r[c.key])}</td>`).join('')}<td><span class="badge ${r.qc_flags.length?'amber':r.manual?'green':'neutral'}" title="${esc(r.qc_flags.join('; '))}">${r.qc_flags.length?`${r.qc_flags.length} flag${r.qc_flags.length>1?'s':''}`:r.manual?'Edited':'Clear'}</span></td><td class="status-cell">${statusSummary(r)}</td></tr>`;
  }).join('') || '<tr><td colspan="8">No measurements match this filter.</td></tr>';
  $('#page-label').textContent=`Page ${state.page+1} of ${pages}`;
  $('#previous-page').disabled=state.page===0;$('#next-page').disabled=state.page>=pages-1;
}
function statusSummary(row) {
  if(!row.status)return '';
  const notable=curves.filter(c=>row.status[c.key]!=='ok');
  return notable.length?notable.map(c=>`<span class="status-tag ${esc(row.status[c.key])}">${c.short} ${esc(row.status[c.key])}</span>`).join(' '):'<span class="status-tag ok">ok</span>';
}
function issueValue(value) {
  if(value===null || value===undefined)return '—';
  return typeof value==='number'?fmt(value,4):`“${esc(value)}”`;
}
function renderReview() {
  const data=state.data, checks=data.checks||{};
  const gr=checks.gr_consistency||{status:'skipped',reason:'Not run'};
  const totals=checks.spectrum_totals||{status:'skipped'};
  $('#review-checks').innerHTML=`<span class="badge ${gr.status==='run'?'green':'amber'}">GR check: ${gr.status==='run'?`factor ${gr.factor}, tolerance ${esc(gr.tolerance)}`:`skipped — ${esc(gr.reason||'')}`}</span>
    <span class="badge ${totals.status==='run'?'green':'neutral'}">Spectrum totals: ${totals.status}</span>
    <span class="badge neutral">${(data.issues||[]).length} issue(s)</span>`;
  $('#issues-body').innerHTML=(data.issues||[]).map(i=>`<tr data-index="${i.index??''}" class="severity-${esc(i.severity)}"><td>${esc(i.code)}</td><td>${i.sample??'run'}</td><td>${i.depth_m==null?'—':fmt(i.depth_m)}</td><td>${esc(i.field)}</td><td>${issueValue(i.original)}</td><td>${esc(i.explanation)}</td><td>${esc(i.action)}</td></tr>`).join('')
    || '<tr><td colspan="7">No validation issues.</td></tr>';
  const approved=new Set(state.approvals.map(a=>`${a.sample}|${a.field}`));
  $('#suggestion-count').textContent=state.suggestions.length?`${state.suggestions.length} suggestion(s) · ${state.suggestions.filter(s=>!s.eligible).length} review-only · ${approved.size} approved`:'Run a preview to list suggestions.';
  $('#suggestions-body').innerHTML=state.suggestions.map(s=>`<tr data-index="${s.index}"><td>${s.eligible?`<input type="checkbox" class="approve" data-sample="${s.sample}" data-field="${esc(s.field)}" ${approved.has(`${s.sample}|${s.field}`)?'checked':''} aria-label="Approve sample ${s.sample} ${esc(s.field)}">`:'<span class="badge amber" title="'+esc(s.action)+'">Review only</span>'}</td><td>${s.sample}</td><td>${fmt(s.depth_m)}</td><td>${esc(s.field)}</td><td>${fmt(s.original,4)}</td><td>${fmt(s.suggested,4)}</td><td>${fmt(s.local_mad,4)}</td><td>${esc(s.reason)}</td></tr>`).join('');
  $('#changes-body').innerHTML=(data.changes||[]).slice(0,500).map(c=>`<tr><td>${c.sample}</td><td>${fmt(c.depth_m)}</td><td>${esc(c.field)}</td><td>${c.original==null?'—':fmt(c.original,4)}</td><td>${fmt(c.value,4)}</td><td>${esc(c.kind)}</td></tr>`).join('')
    || '<tr><td colspan="6">No values differ from the original readings.</td></tr>';
}
async function previewSuggestions() {
  const result=await busy('Preparing spike suggestions…',()=>api(`/api/datasets/${state.data.id}/preview`,{
    method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({options:optionsFromForm(),edits:state.edits})}));
  if(!result)return;
  state.suggestions=result.suggestions;
  const keys=new Set(result.suggestions.filter(s=>s.eligible).map(s=>`${s.sample}|${s.field}`));
  state.approvals=state.approvals.filter(a=>keys.has(`${a.sample}|${a.field}`));
  renderReview();
  toast(`${result.suggestions.length} suggestion(s). Nothing changes until you approve and apply.`);
}
function markDirty() {state.dirty=true;renderDirty();}
function renderDirty() {
  $('#pending-message').textContent=state.dirty?'You have pending corrections. Generate will apply them first.':'Your changes are saved. Generate a result when you are ready.';
  $('#pending-message').className=state.dirty?'pending':'';
  $('#save-status').textContent=state.dirty?'Pending corrections':'Original data preserved';
  $('#save-status').className='badge '+(state.dirty?'amber':'green');
  $('#edit-summary').hidden=!state.edits.length;
  $('#edit-summary').textContent=`${state.edits.length} manual correction${state.edits.length===1?'':'s'} ${state.dirty?'in this draft':'applied'}. Select a measurement to edit or remove its correction.`;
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
  if(!reset && !$('#processing-form').reportValidity())return false;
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
function openEdit() {
  const row=state.data.raw[state.selected];
  $('#edit-context').textContent=`Sample #${row.sample} · original depth ${fmt(row.depth_m)} m`;
  updateEditField();$('#edit-dialog').showModal();
}
function updateEditField() {
  const row=state.data.raw[state.selected],field=$('#edit-field').value;
  const existing=state.edits.find(e=>e.sample===row.sample&&e.field===field);
  $('#edit-original').textContent=`Original reading: ${fmt(row[field],5)} · Applied result: ${fmt(state.data.processed[state.selected][field],5)}`;
  $('#edit-value').value=existing?.value ?? row[field] ?? '';
  $('#edit-reason').value=existing?.reason ?? '';
  $('#remove-edit').hidden=!existing;
}
function switchTab(tab) {
  state.tab=tab;
  $$('[data-tab]').forEach(el=>{el.classList.toggle('selected',el.dataset.tab===tab);el.setAttribute('aria-selected',String(el.dataset.tab===tab));});
  ['tracks','spectrum','table','review'].forEach(t=>$(`#${t}-panel`).hidden=t!==tab);
  $('#show-errors').closest('label').hidden=tab!=='tracks';
  if(tab==='spectrum')renderSpectrum();
  if(tab==='table')renderTable();
  if(tab==='review')renderReview();
}
// Recorded replay: frames in acquisition order at the recorded intervals.
function stopReplay(clear=false) {
  clearTimeout(state.replay.timer);
  state.replay.playing=false;
  if(clear){state.replay.timeline=null;state.replay.position=0;}
  if($('#replay-play'))$('#replay-play').textContent='Play';
}
function replayStatus(message) {
  const t=state.replay.timeline;
  const problems=t&&t.problems.length?` · ${t.problems.length} timing problem(s): ${t.problems.slice(0,3).map(p=>`#${p.sample} ${p.code}`).join(', ')}`:'';
  $('#replay-status').textContent=message+problems;
}
function showFrame(position) {
  const t=state.replay.timeline, frame=t.frames[position];
  state.replay.position=position;
  select(frame.index);
  const pageRows=state.sorted.filter(i=>!$('#flagged-only').checked || state.data.processed[i].qc_flags.length);
  const at=pageRows.indexOf(frame.index);
  if(at>=0 && Math.floor(at/25)!==state.page){state.page=Math.floor(at/25);renderTable();}
  if(state.tab==='spectrum')renderSpectrum();
  replayStatus(`Recorded replay · sample #${frame.sample} · t = ${fmt(frame.offset_s,1)} s of ${fmt(t.duration_s,1)} s`);
}
function scheduleNext() {
  const t=state.replay.timeline,next=state.replay.position+1;
  if(next>=t.frames.length){stopReplay();replayStatus('Recorded replay finished.');return;}
  const wait=(t.frames[next].offset_s-t.frames[state.replay.position].offset_s)*1000/Number($('#replay-speed').value);
  state.replay.timer=setTimeout(()=>{if(!state.replay.playing)return;showFrame(next);scheduleNext();},Math.max(0,wait));
}
async function toggleReplay() {
  if(state.replay.playing){stopReplay();replayStatus('Recorded replay paused.');return;}
  if(!state.replay.timeline){
    const timeline=await busy('Preparing recorded replay…',()=>api(`/api/datasets/${state.data.id}/replay`));
    if(!timeline)return;
    if(!timeline.available){toast(timeline.reason,true);return;}
    state.replay.timeline=timeline;state.replay.position=0;
  }
  state.replay.playing=true;$('#replay-play').textContent='Pause';
  showFrame(state.replay.position);scheduleNext();
}
function restartReplay() {
  if(!state.replay.timeline){toggleReplay();return;}
  const playing=state.replay.playing;stopReplay();showFrame(0);
  if(playing){state.replay.playing=true;$('#replay-play').textContent='Pause';scheduleNext();}
}
async function uploadFiles(files,attachmentsOnly=false) {
  if(!files.length)return;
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
    if(measurement)acceptDataset(dataset,true);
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
function summaryPairs() {
  const d=state.data;
  return [['Hole / run',`${d.metadata.hole_id} / ${d.metadata.run_id}`],['Measurements',d.raw.length],['Depth shift',`${fmt(d.options.depth_shift)} m`],
    ['Smoothing',d.options.smooth_m?`${fmt(d.options.smooth_m)} m`:'None'],['Despike',d.options.despike?`Hampel preview · ${(d.approvals||[]).length} approved`:'Off'],
    ['Manual corrections',d.edits.length],['Changed values',(d.changes||[]).length],
    ['GR check',d.checks?.gr_consistency?.status==='run'?`factor ${d.checks.gr_consistency.factor}`:'skipped'],['Saved revision',d.history.length],['Flagged samples',d.processed.filter(r=>r.qc_flags.length).length]];
}
function renderResult() {
  $('#result-subtitle').textContent=`${state.data.metadata.hole_id} / ${state.data.metadata.run_id} · ${state.data.processed.length} measurements · revision ${state.data.history.length}`;
  $('#result-summary').innerHTML=summaryPairs().map(([k,v])=>`<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('');
  $('[data-export="spectra"]').disabled=!state.data.spectra.some(Boolean);
}
function exportHeatmap() {
  const canvas=document.createElement('canvas');canvas.width=1400;canvas.height=420;
  const kind=state.data.spectra.some(Boolean)?'spectra':'stabilized';drawHeatmap(canvas,kind,false);
  return {canvas,kind};
}
async function pngExport() {
  await busy('Rendering your log and spectrum…',async()=>{
    const svg=svgTracks(true),url=URL.createObjectURL(new Blob([svg],{type:'image/svg+xml'}));
    try{
      const image=new Image();await new Promise((resolve,reject)=>{image.onload=resolve;image.onerror=()=>reject(new Error('The chart image could not be rendered.'));image.src=url;});
      const canvas=document.createElement('canvas');canvas.width=1800;canvas.height=2160;
      const ctx=canvas.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,1800,2160);
      ctx.fillStyle='#203b3c';ctx.font='38px Arial';ctx.fillText(`DrillX · ${state.data.metadata.hole_id} / ${state.data.metadata.run_id}`,70,70);
      ctx.fillStyle='#7c8f74';ctx.font='20px Arial';ctx.fillText(`${state.data.raw.length} measurements · Revision ${state.data.history.length} · Depth in metres`,70,111);
      ctx.drawImage(image,30,145,1740,1373);
      const heat=exportHeatmap();ctx.fillStyle='#203b3c';ctx.font='26px Arial';ctx.fillText(heat.kind==='spectra'?'Original spectrum · raw channels':'Original stabilized spectrum · bins',70,1590);
      ctx.drawImage(heat.canvas,120,1630,1600,330);
      ctx.fillStyle='#7c8f74';ctx.font='18px Arial';ctx.fillText('Depth increases downward · channel / bin index → · log intensity',120,2000);
      ctx.fillText('GR and TFD interpretation require validation against acquisition software.',70,2055);
      ctx.fillText('Dashed: original readings. Solid: processed. Spectrum values are unchanged.',70,2090);
      const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
      if(!blob)throw new Error('Image generation failed.');
      saveBlob(blob,`${state.data.metadata.hole_id.replace(/[^a-z0-9_-]/gi,'_')}_log.png`);
    }finally{URL.revokeObjectURL(url);}
  });
}
function preparePrint() {
  const heat=exportHeatmap();
  $('#print-report').innerHTML=`<div class="eyebrow">DRILLX · SPECTRAL GAMMA</div><h1>${esc(state.data.metadata.hole_id)} / ${esc(state.data.metadata.run_id)}</h1><p>Source: ${esc(state.data.metadata.filename)} · ${state.data.raw.length} measurements · Revision ${state.data.history.length}</p>${svgTracks(true)}<p>Depth increases downward. Solid: processed. Dashed: original. K (%), U (ppm), Th (ppm), GR (API, candidate).</p><div class="print-spectrum"><h2>Original ${heat.kind==='spectra'?'raw':'stabilized'} spectrum</h2><p>Depth increases downward. Channel / bin index increases to the right. Log intensity. Spectrum values are unchanged.</p><img src="${heat.canvas.toDataURL()}" alt="Spectrum heat map"><h2>Processing summary</h2><dl>${summaryPairs().map(([k,v])=>`<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('')}</dl><div class="print-notes">${state.data.metadata.warnings.map(w=>`<p>${esc(w)}</p>`).join('')}</div></div>`;
}
renderIcons();
$$('[data-step]').forEach(el=>el.addEventListener('click',async()=>{
  if(el.dataset.step==='export' && state.dirty && !await applyCorrections())return;
  switchStep(el.dataset.step);
}));
$$('[data-tab]').forEach(el=>el.addEventListener('click',()=>switchTab(el.dataset.tab)));
$('#workspace-nav').addEventListener('click',()=>switchStep(state.data?'review':'upload'));
$('#new-file').addEventListener('click',()=>switchStep('upload'));
$('#browse-button').addEventListener('click',()=>$('#file-input').click());
$('#file-input').addEventListener('change',e=>uploadFiles([...e.target.files]));
$('#attach-button').addEventListener('click',()=>{
  if(state.dirty){toast('Apply pending corrections before attaching spectra.',true);return;}
  $('#spectrum-input').click();
});
$('#spectrum-input').addEventListener('change',e=>uploadFiles([...e.target.files],true));
$('#load-sample').addEventListener('click',()=>busy('Extracting the S5 acquisition and spectra…',async()=>{
  acceptDataset(await api('/api/sample',{method:'POST'}),true);toast('S5 loaded. Select a depth to start exploring.');
}));
for(const event of ['dragenter','dragover'])$('#dropzone').addEventListener(event,e=>{e.preventDefault();$('#dropzone').classList.add('dragging');});
for(const event of ['dragleave','drop'])$('#dropzone').addEventListener(event,e=>{e.preventDefault();$('#dropzone').classList.remove('dragging');});
$('#dropzone').addEventListener('drop',e=>uploadFiles([...e.dataTransfer.files]));
$('#guide-button').addEventListener('click',()=>$('#guide-dialog').showModal());
$$('.close-dialog').forEach(el=>el.addEventListener('click',()=>el.closest('dialog').close()));
$('#depth-slider').addEventListener('input',e=>select(state.sorted[Number(e.target.value)]));
$('#track-chart').addEventListener('click',e=>{
  const box=$('#track-chart svg').getBoundingClientRect(),{height,top,bottom}=chartLayout;
  const y=(e.clientY-box.top)/box.height*height;
  if(y<top || y>bottom)return;
  const bounds=depthBounds();select(nearestDepth(bounds.min+(y-top)/(bottom-top)*(bounds.max-bounds.min)));
});
$('#heatmap').addEventListener('click',e=>{const box=e.target.getBoundingClientRect(),bounds=depthBounds();select(nearestDepth(bounds.min+(e.clientY-box.top)/box.height*(bounds.max-bounds.min)));});
$('#spectrum-kind').addEventListener('change',renderSpectrum);
$('#show-errors').addEventListener('change',renderCharts);
$('#flagged-only').addEventListener('change',()=>{state.page=0;renderTable();});
$('#previous-page').addEventListener('click',()=>{state.page--;renderTable();});
$('#next-page').addEventListener('click',()=>{state.page++;renderTable();});
function tableSelect(e){const row=e.target.closest('tr[data-index]');if(row)select(Number(row.dataset.index));}
$('#table-body').addEventListener('click',tableSelect);
$('#table-body').addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();tableSelect(e);}});
$('#processing-form').addEventListener('input',markDirty);
$('#processing-form').addEventListener('change',markDirty);
$('#processing-form').addEventListener('submit',async e=>{e.preventDefault();await applyCorrections();});
$('#reset-button').addEventListener('click',()=>applyCorrections(true));
$('#preview-button').addEventListener('click',()=>{if(!$('#despike').checked){$('#despike').checked=true;markDirty();}previewSuggestions();});
$('#suggestions-body').addEventListener('change',e=>{
  const box=e.target.closest('input.approve');if(!box)return;
  const sample=Number(box.dataset.sample),field=box.dataset.field;
  state.approvals=state.approvals.filter(a=>!(a.sample===sample&&a.field===field));
  if(box.checked)state.approvals.push({sample,field});
  markDirty();renderReview();
});
for(const body of ['#issues-body','#suggestions-body'])$(body).addEventListener('click',e=>{
  if(e.target.closest('input'))return;
  const row=e.target.closest('tr[data-index]');if(row && row.dataset.index!=='')select(Number(row.dataset.index));
});
$('#replay-play').addEventListener('click',toggleReplay);
$('#replay-restart').addEventListener('click',restartReplay);
$('#replay-speed').addEventListener('change',()=>{if(state.replay.playing){clearTimeout(state.replay.timer);scheduleNext();}});
$('#test-mode-button').addEventListener('click',openTestMode);
$('#test-form').addEventListener('submit',runTest);
$('#test-source').addEventListener('change',()=>resetTestReport());
$('#edit-sample').addEventListener('click',openEdit);
$('#edit-field').addEventListener('change',updateEditField);
$('#edit-form').addEventListener('submit',e=>{
  e.preventDefault();const sample=state.data.raw[state.selected].sample,field=$('#edit-field').value;
  state.edits=state.edits.filter(edit=>!(edit.sample===sample&&edit.field===field));
  state.edits.push({sample,field,value:Number($('#edit-value').value),reason:$('#edit-reason').value.trim()});
  markDirty();$('#edit-dialog').close();toast('Correction saved to the draft. Apply corrections to update the curves.');
});
$('#remove-edit').addEventListener('click',()=>{
  const sample=state.data.raw[state.selected].sample,field=$('#edit-field').value;
  state.edits=state.edits.filter(e=>!(e.sample===sample&&e.field===field));markDirty();$('#edit-dialog').close();
});
$('#generate-button').addEventListener('click',async()=>{if(state.dirty && !await applyCorrections())return;switchStep('export');});
$('#back-to-review').addEventListener('click',()=>switchStep('review'));
$('#download-bundle').addEventListener('click',()=>download('zip'));
$$('[data-export]').forEach(el=>el.addEventListener('click',()=>{
  const kind=el.dataset.export;
  if(kind==='png')return pngExport();
  if(kind==='pdf'){preparePrint();window.print();return;}
  download(kind);
}));
$('#xyz-form').addEventListener('submit',e=>{e.preventDefault();const q=new URLSearchParams({x:$('#collar-x').value,y:$('#collar-y').value,z:$('#collar-z').value});download('xyz','?'+q);});
window.addEventListener('beforeprint',()=>{if(state.data)preparePrint();});
window.addEventListener('beforeunload',e=>{if(state.dirty){e.preventDefault();e.returnValue='';}});
async function openTestMode() {
  if(!$('#test-types').children.length){
    const result=await busy('Loading error types…',()=>api('/api/test-mode/types'));
    if(!result)return;
    $('#test-types').innerHTML=Object.entries(result.types).map(([key,label])=>`<label class="check-label"><input type="checkbox" value="${esc(key)}" ${['spike','text_value','time_reversal','frozen_signal'].includes(key)?'checked':''}>${esc(label)}</label>`).join('');
  }
  syncTestSource();
  $('#test-dialog').showModal();
}
// A score is only a percentage when it was measured; empty or rejected trials show "not scored".
function pct(value){return typeof value==='number'&&Number.isFinite(value)?`${(value*100).toFixed(1)}%`:'not scored';}
function resetTestReport(message='') {
  testRun++;
  $('#test-report').innerHTML=message?`<p class="test-progress">${esc(message)}</p>`:'';
  $('#test-report').removeAttribute('aria-busy');
  $$('#test-form button,#test-form input,#test-form select').forEach(el=>el.disabled=false);
  syncTestSource();
}
function syncTestSource() {
  const current=$('#test-source').querySelector('[value="current"]');
  current.disabled=!state.data || state.data.metadata.format!=='CSV';
  if(current.disabled && $('#test-source').value==='current')$('#test-source').value='synthetic';
}
function renderTestReport(result) {
  const r=result.report;
  const list=(items,fn)=>items.length?`<ul>${items.slice(0,40).map(fn).join('')}</ul>`:'<p>None.</p>';
  const types=Object.entries(r.by_type||{}).map(([k,t])=>`<li><strong>${esc(k)}</strong>: ${t.injected} of ${t.requested} injected${t.caught!=null?`, ${t.caught} caught`:''}${t.unassessable?`, ${t.unassessable} not assessable (not scored)`:''}${t.reason?` — ${esc(t.reason)}`:''}</li>`).join('');
  const scored=r.assessable;
  $('#test-report').innerHTML=`<p class="badge amber">${esc(result.label)} · seed ${result.seed} · rate ${result.rate}</p>
    ${r.message?`<p class="${scored?'':'test-error'}">${esc(r.message)}</p>`:''}
    ${r.rejected?`<p><strong>File rejected</strong> (${r.expected_rejection?'expected':'unexpected'}): ${esc(r.rejection.message)}</p>`:''}
    <p class="dialog-note">GR calibration: ${r.calibration?.gr_factor?`${r.calibration.gr_factor} (${esc(r.calibration.source)})`:'unknown — gamma spikes cannot be tested'}</p>
    <h3>Requested and injected by type</h3><ul>${types}</ul>
    <dl class="test-scores"><dt>Injected events</dt><dd>${r.injected_events} of ${r.requested_events} requested</dd><dt>Baseline warnings (excluded)</dt><dd>${r.baseline_warnings}</dd>
    <dt>Caught</dt><dd>${scored?r.caught.length:'—'}</dd><dt>Missed</dt><dd>${scored?r.missed.length:'—'}</dd><dt>Additional new flags</dt><dd>${scored?r.additional.length:'—'}</dd>
    <dt>Precision</dt><dd>${pct(r.precision)}</dd><dt>Recall</dt><dd>${pct(r.recall)}</dd><dt>F1</dt><dd>${pct(r.f1)}</dd></dl>
    ${scored?`<h3>Missed</h3>${list(r.missed,m=>`<li>#${m.sample??'run'} ${esc(m.field)} · ${esc(m.type)}</li>`)}
    <h3>Additional flags</h3><p class="dialog-note">Not linked to an injected error. These are not proven false positives.</p>${list(r.additional,a=>`<li>#${a.sample??'run'} ${esc(a.field)} · ${esc(a.code)}</li>`)}`:''}
    <h3>Answer key</h3>${list(result.answer_key,k=>`<li>#${k.sample??'run'} ${esc(k.column||k.field)} · ${esc(k.type)}${k.injected!=null?` → “${esc(k.injected)}”`:''}</li>`)}`;
}
async function runTest(e) {
  e.preventDefault();
  const types=$$('#test-types input:checked').map(el=>el.value);
  if(!types.length){resetTestReport();$('#test-report').innerHTML='<p class="test-error">Choose at least one error type.</p>';return;}
  const source=$('#test-source').value==='current'&&state.data?state.data.id:'synthetic';
  const body=JSON.stringify({source,types,rate:Number($('#test-rate').value),seed:Number($('#test-seed').value)});
  resetTestReport('Running: injecting errors into a copy and validating…');  // clears the previous score now
  const run=testRun, controls=$$('#test-form button,#test-form input,#test-form select');
  controls.forEach(el=>{if(!el.classList.contains('close-dialog'))el.disabled=true;});
  $('#test-report').setAttribute('aria-busy','true');
  try {
    const result=await api('/api/test-mode',{method:'POST',headers:{'Content-Type':'application/json'},body});
    if(run!==testRun)return;  // a newer run or a dataset change superseded this response
    renderTestReport(result);
  } catch(error) {
    if(run!==testRun)return;
    $('#test-report').innerHTML=`<p class="test-error" role="alert">The test run failed: ${esc(error.message)}. No score is shown for this run.</p>`;
  } finally {
    if(run===testRun){
      $('#test-report').removeAttribute('aria-busy');
      controls.forEach(el=>el.disabled=false);
      syncTestSource();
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
