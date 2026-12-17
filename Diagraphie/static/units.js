const $=selector=>document.querySelector(selector);
let context;
const state={id:null,data:null,request:0,reload:true,loading:false,generating:false,error:'',windowDraft:null};
const fields=[{key:'K_pct',label:'Potassium K',unit:'%',color:'#578bad'},{key:'U_ppm',label:'Uranium U',unit:'ppm',color:'#5a9269'},{key:'Th_ppm',label:'Thorium Th',unit:'ppm',color:'#c37c64'}];
const colors=['#eee0c5','#dce8cc','#cedfe0','#ecd0c0','#dfd5e9','#d6e2bd','#d3e4ef','#f1dfb6'];
const layout={width:1100,height:740,left:66,top:105,bottom:680,right:1010};
const statuses={not_generated:'À générer',proposed:'Proposition automatique',adjusted:'Ajustée',reviewed:'Revue par le géologue'};
const endpoint=()=>`/api/datasets/${context.getDataset().id}/units`;
const stale=()=>Boolean(state.data?.stale||state.data?.generated_at&&state.data.source_revision!==context.getDataset().history.length);
const wrongLogVersion=()=>state.data&&state.data.processing_revision!==context.getDataset().history.length;
const current=()=>Boolean(state.data?.generated_at&&!stale()&&!wrongLogVersion());
const windowChanged=()=>state.windowDraft!==null&&(state.windowDraft===''||Number(state.windowDraft)!==state.data?.settings.window_m);
const activeStatus=()=>windowChanged()?'Largeur à appliquer':stale()?'À recalculer':statuses[state.data?.status]||'À générer';
function extent(){const depths=context.getDataset().processed.map(row=>row.depth_m);let min=Math.min(...depths),max=Math.max(...depths);if(min===max)max=min+1;return {min,max};}
const short=value=>Math.abs(value)>=100000?Number(value).toExponential(1):context.fmt(value,Math.abs(value)>10?0:2);
function chart(){
 const {width:W,height:H,left:L,top:T,bottom:B,right:R}=layout,{min,max}=extent();
 const y=depth=>T+(depth-min)/(max-min)*(B-T),tw=(R-L)/4;
 const rows=context.getDataset().processed.slice().sort((a,b)=>a.depth_m-b.depth_m);
 const usable=current(),units=usable?state.data.units:[];
 const esc=context.esc;
 const appliedWindow=usable?`Largeur appliquée : ${esc(Number(state.data.settings.window_m).toLocaleString('fr-FR',{maximumFractionDigits:6}))} m · `:'';
 let svg=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="Profils K U Th et limites géologiques proposées" style="font-family:Inter,Arial,sans-serif"><rect width="${W}" height="${H}" fill="#fff"/><text x="${L}" y="24" font-size="14" fill="#355b48">${esc(context.getDataset().metadata.filename)} · ${esc(activeStatus())}</text><text x="${L}" y="45" font-size="10" fill="#88967e">${appliedWindow}Profondeurs appliquées · limites à vérifier par le géologue</text>`;
 const decimals=max-min<1?3:max-min<10?2:1;
 for(let i=0;i<=8;i++){
  const d=min+(max-min)*i/8;svg+=`<line x1="${L}" y1="${y(d)}" x2="${R}" y2="${y(d)}" stroke="#e8ede4"/><text x="${L-10}" y="${y(d)+4}" text-anchor="end" font-size="11" fill="#839276">${context.fmt(d,decimals)}</text>`;
 }
 svg+=`<text transform="translate(14 ${(T+B)/2}) rotate(-90)" text-anchor="middle" font-size="11" fill="#79906b">Profondeur (m) ↓</text>`;
 fields.forEach((field,index)=>{
  const left=L+index*tw+8,right=L+(index+1)*tw-13;
  const values=rows.map(row=>row[field.key]).filter(value=>typeof value==='number'&&Number.isFinite(value)&&value>=0);
  const high=Math.max(0,...values)||1,x=value=>left+(value/high)*(right-left);
  svg+=`<rect x="${left}" y="57" width="${right-left}" height="40" rx="3" fill="${field.color}13"/><text x="${left+10}" y="74" font-size="13" fill="${field.color}" font-weight="600">${field.label} (${field.unit})</text>`;
  for(let j=0;j<=2;j++)svg+=`<line x1="${left+(right-left)*j/2}" y1="${T}" x2="${left+(right-left)*j/2}" y2="${B}" stroke="#eef1ea"/><text x="${left+(right-left)*j/2}" y="92" font-size="10" text-anchor="${j===0?'start':j===2?'end':'middle'}" fill="#89977e">${short(high*j/2)}</text>`;
  let started=false,previous=null;
  const step=state.data?.summary.nominal_step_m;
  const path=rows.map(row=>{
   const value=row[field.key];
   if(value===null||!Number.isFinite(value)||value<0){started=false;return '';}
   if(previous!==null&&step&&row.depth_m-previous>step*1.5+1e-9)started=false;
   const result=`${started?'L':'M'}${x(value).toFixed(2)},${y(row.depth_m).toFixed(2)}`;started=true;previous=row.depth_m;return result;
  }).join(' ');
  svg+=`<path data-units-curve="${field.key}" d="${path}" fill="none" stroke="${field.color}" stroke-width="1.7" stroke-linejoin="round"/>`;
 });
 const ul=L+3*tw+8,ur=R-13;
 svg+=`<rect x="${ul}" y="57" width="${ur-ul}" height="40" rx="3" fill="#eff3e8"/><text x="${ul+10}" y="80" font-size="13" fill="#5c7650" font-weight="600">Unités proposées</text><rect x="${ul}" y="${T}" width="${ur-ul}" height="${B-T}" fill="#f3f4f0"/>`;
 for(const unit of units){
  const height=y(unit.bottom_m)-y(unit.top_m);
  svg+=`<rect data-proposed-unit="${unit.number}" x="${ul}" y="${y(unit.top_m)}" width="${ur-ul}" height="${height}" fill="${colors[(unit.number-1)%colors.length]}"/>`;
  if(height>16)svg+=`<text x="${(ul+ur)/2}" y="${y((unit.top_m+unit.bottom_m)/2)+4}" text-anchor="middle" font-size="${height>35?13:10}" fill="#46604b">Unité ${unit.number}</text>`;
 }
 if(!usable)svg+=`<text x="${(ul+ur)/2}" y="${(T+B)/2}" text-anchor="middle" font-size="11" fill="#929d88">${stale()?'À recalculer':'Générer une proposition'}</text>`;
 if(usable)for(const boundary of state.data.boundaries){
  const yy=y(boundary.depth_m),id=esc(boundary.id);
  svg+=`<g data-unit-boundary="${id}"><line x1="${L}" y1="${yy}" x2="${R}" y2="${yy}" stroke="#53745c" stroke-width="1.3" stroke-dasharray="6 4"/><text x="${R+14}" y="${yy+4}" font-size="11" fill="#53745c">${context.fmt(boundary.depth_m,3)} m</text></g>`;
 }
 svg+=`<text x="${L}" y="720" font-size="10" fill="#89967d">${usable?`${units.length} zones · ${state.data.boundaries.length} limites proposées`:stale()?'Recalculez la proposition pour actualiser les unités.':'Les courbes sont affichées avant toute interprétation.'}</text></svg>`;
 return svg;
}
function renderSummary(){
 const units=current()?state.data.units:[];
 $('#units-summary-body').innerHTML=units.map(unit=>`<tr><td><i class="units-color" style="background:${colors[(unit.number-1)%colors.length]}"></i>Unité ${unit.number}</td><td>${context.fmt(unit.top_m,3)}</td><td>${context.fmt(unit.bottom_m,3)}</td><td>${context.fmt(unit.thickness_m,3)}</td>${fields.map(f=>`<td>${context.fmt(unit.means[f.key],3)}</td>`).join('')}<td>${unit.reading_count}</td></tr>`).join('')||'<tr><td colspan="8" class="lab-empty">Générez une proposition à partir du levé actuel.</td></tr>';
 $('#units-count').textContent=units.length?`${units.length} intervalle${units.length>1?'s':''}`:'';
}
function renderButtons(){
 $('#units-status').textContent=activeStatus();$('#units-status').className='badge '+(state.data?.status==='reviewed'&&current()&&!windowChanged()?'green':'neutral');
 $('#units-detect').disabled=state.loading||state.generating||wrongLogVersion()||!state.data&&!state.error;
 $('#units-detect').textContent=state.generating?'Analyse en cours…':state.error&&!state.data?'Réessayer':state.data?.generated_at?'Recalculer la proposition':'Générer une proposition';
 $('#units-export-csv').disabled=!current()||windowChanged();
 $('#units-export-plot').disabled=!current()||windowChanged();
}
function renderWindow(){
 const input=$('#units-window'),value=state.windowDraft??String(state.data?.settings.window_m??.5);
 if(input.value!==value)input.value=value;
 input.disabled=state.loading||state.generating||!state.data||Boolean(wrongLogVersion());
 const width=Number(value),valid=value!==''&&Number.isFinite(width)&&width>=.1&&width<=10;
 const half=(width/2).toLocaleString('fr-FR',{maximumFractionDigits:6});
 $('#units-window-help').textContent=valid?`${half} m avant + ${half} m après.${windowChanged()?' Recalculez pour appliquer.':''}`:'Saisissez une largeur totale entre 0,1 et 10 m.';
}
function render(){
 $('#units-chart').innerHTML=chart();renderSummary();renderButtons();renderWindow();
 const data=state.data;
 $('#units-load-status').textContent=state.loading?'Chargement des résultats…':state.error;
 $('#units-load-status').hidden=!state.loading&&!state.error;
 const note=wrongLogVersion()?'Le levé a changé dans une autre session. Rechargez la page avant de continuer.':stale()?'Les mesures gamma ont changé. Recalculez la proposition pour actualiser les intervalles.':data?.generated_at?`${data.coverage.length>1?'Les espaces gris correspondent aux interruptions de données. ':''}${data.summary.excluded_readings?`${data.summary.excluded_readings} mesures exclues de l’analyse. `:''}${data.summary.flagged_readings&&!data.settings.exclude_flagged?'Les mesures signalées par le contrôle qualité sont incluses. ':''}${data.summary.boundary_limit_reached?'Maximum de 200 limites atteint. ':''}`:'';
 $('#units-coverage-note').textContent=note;$('#units-coverage-note').hidden=!note;
}
function accept(data){
 state.data=data;state.reload=false;state.error='';
 render();
}
export async function openUnits(force=false){
 const dataset=context.getDataset();if(!dataset)return;
 if(state.id!==dataset.id){state.id=dataset.id;state.data=null;state.reload=true;state.generating=false;state.error='';state.windowDraft=null;}
 $('#units-context').textContent=`${dataset.metadata.filename} · ${dataset.raw.length} mesures · levé ${dataset.metadata.hole_id}`;
 if(!force&&!state.reload&&state.data){render();return;}
 const request=++state.request,id=dataset.id;state.loading=true;state.error='';
 render();
 try{const data=await context.api(`/api/datasets/${id}/units`);if(request!==state.request||context.getDataset().id!==id)return;state.loading=false;accept(data);}
 catch(error){if(request===state.request){state.loading=false;state.error=error.message;render();}}
}
export function unitsDatasetChanged(){state.reload=true;state.request++;state.loading=false;state.generating=false;}
export function initializeUnits(options){
 context=options;
 $('#units-window').addEventListener('input',event=>{state.windowDraft=event.target.value;render();});
 $('#units-comparison-form').addEventListener('submit',async event=>{
  event.preventDefault();
  if(!event.currentTarget.reportValidity())return;
  if(state.loading||state.generating)return;
  if(!state.data){await openUnits(true);return;}
  if(wrongLogVersion())return;
  const id=state.id,request=++state.request;
  const settings={...state.data.settings,window_m:Number($('#units-window').value)};
  state.generating=true;renderButtons();renderWindow();
  try{
   const data=await context.busy('Analyse des variations K, U et Th…',()=>context.api(endpoint(),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({operation:'detect',settings,expected_revision:state.data.revision,expected_processing_revision:state.data.processing_revision})}));
   if(data&&request===state.request&&context.getDataset().id===id){state.windowDraft=null;accept(data);context.toast(`${data.boundaries.length} limites proposées.`);}
  }finally{if(request===state.request){state.generating=false;renderButtons();renderWindow();}}
 });
 $('#units-export-csv').addEventListener('click',()=>{const a=document.createElement('a');a.href=`/api/datasets/${context.getDataset().id}/export/units`;a.download='';a.click();});
 $('#units-export-plot').addEventListener('click',()=>{
  const blob=new Blob([chart()],{type:'image/svg+xml;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=`${context.getDataset().metadata.hole_id.replace(/[^a-z0-9_-]/gi,'_')}_geological_units.svg`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 });
}
