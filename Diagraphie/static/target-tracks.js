const $=selector=>document.querySelector(selector);
const palette=['#c9ac7a','#9db56c','#83b3c1','#d89b78','#ac8bc5','#83b59c','#d6b566','#93aed0'];
const layerColors=['#eee0c5','#dce8cc','#cedfe0','#ecd0c0','#dfd5e9','#d6e2bd','#d3e4ef','#f1dfb6'];
const fields=[{key:'K_pct',label:'Potassium K (%)',color:'#578bad'},{key:'U_ppm',label:'Uranium U (ppm)',color:'#5a9269'},{key:'Th_ppm',label:'Thorium Th (ppm)',color:'#c37c64'}];
const format=value=>Number(value).toLocaleString('fr-FR',{maximumFractionDigits:3});
let context,application,model,stamp,layers;
const hasUnits=()=>Boolean(layers?.units.length);
const threshold=()=>Number($('#target-tracks-threshold').value);
const valid=()=>Boolean(application&&$('#target-tracks-threshold').checkValidity());
const rows=()=>application.rows.slice().sort((a,b)=>a.depth_m-b.depth_m||a.sample-b.sample);
function bands(points,key){
 const result=[];
 for(const row of points){
  const value=key(row),previous=result.at(-1);
  if(previous&&previous.value===value&&row.from_m<=previous.bottom_m+1e-8){previous.bottom_m=Math.max(previous.bottom_m,row.to_m);previous.readings++;previous.peak=Math.max(previous.peak,row.estimated_P2O5_pct??0);}
  else result.push({value,top_m:row.from_m,bottom_m:row.to_m,readings:1,peak:row.estimated_P2O5_pct??0});
 }
 return result;
}
function candidates(points){return bands(points,r=>r.estimated_P2O5_pct==null?null:r.estimated_P2O5_pct>=threshold()).filter(b=>b.value===true);}
export function targetTracksSVG(){
 if(!valid())return '';
 const points=rows(),W=1500,H=hasUnits()?Math.max(1000,Math.min(1800,layers.units.length*48+220)):900,L=70,R=1450,T=115,B=H-95,tw=(R-L)/6;
 let low=Math.min(...points.map(r=>r.depth_m)),high=Math.max(...points.map(r=>r.depth_m));if(low===high)high=low+1;
 const y=depth=>T+(depth-low)/(high-low)*(B-T),esc=context.esc;
 const origin=application.preview?'APERÇU · À CALCULER':application.origin==='synthetic'?'SIMULATION':'EXPLORATOIRE';
 const subtitle=application.preview?application.message:`Unités proposées à partir de K/U/Th · P₂O₅ estimé avec le modèle ${model.source_log_ids.join(', ')} · seuil ≥ ${format(threshold())} %`;
 let svg=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="K U Th, unités proposées, P2O5 estimé et intervalles potentiellement phosphatés sur le levé actif" style="font-family:Inter,Arial,sans-serif"><rect width="${W}" height="${H}" fill="white"/><text x="${L}" y="27" font-size="16" fill="#355c48">${origin} · levé cible ${esc(application.log_id)} · ${esc(context.getDataset().metadata.filename)}</text><text x="${L}" y="49" font-size="11" fill="#839477">${esc(subtitle)}</text>`;
 for(let i=0;i<=10;i++){
  const depth=low+(high-low)*i/10;
  svg+=`<line x1="${L}" y1="${y(depth)}" x2="${R}" y2="${y(depth)}" stroke="#e7ede2"/><text x="${L-10}" y="${y(depth)+4}" text-anchor="end" font-size="11" fill="#839477">${format(depth)}</text>`;
 }
 const names=[...fields.map(f=>f.label),'Unités proposées','P₂O₅ estimé (%)','Intervalles potentiels'];
 names.forEach((name,i)=>{
  const left=L+i*tw+7;
  svg+=`<g data-target-track="${[...fields.map(f=>f.key),'units','estimated_P2O5_pct','candidates'][i]}"><rect x="${left}" y="66" width="${tw-17}" height="36" rx="3" fill="#edf3e7"/><text x="${left+9}" y="88" font-size="12" fill="${fields[i]?.color||'#55774e'}">${name}</text></g>`;
 });
 function curve(key,index,color){
  const left=L+index*tw+9,right=L+(index+1)*tw-14;
  const maximum=Math.max(1,...points.map(r=>r[key]).filter(v=>typeof v==='number'&&Number.isFinite(v)&&v>=0));
  const x=value=>left+value/maximum*(right-left);
  for(let i=0;i<=2;i++)svg+=`<line x1="${x(maximum*i/2)}" y1="${T}" x2="${x(maximum*i/2)}" y2="${B}" stroke="#eff2ea"/><text x="${x(maximum*i/2)}" y="110" font-size="9" text-anchor="${i===0?'start':i===2?'end':'middle'}" fill="#88997c">${format(maximum*i/2)}</text>`;
  let previous=null,started=false;
  const path=points.map(row=>{
   const value=row[key];if(typeof value!=='number'||!Number.isFinite(value)||value<0){previous=null;started=false;return '';}
   if(previous&&application.nominal_step_m&&row.depth_m-previous.depth_m>application.nominal_step_m*1.5+1e-9)started=false;
   const part=`${started?'L':'M'}${x(value).toFixed(2)},${y(row.depth_m).toFixed(2)}`;previous=row;started=true;return part;
  }).join(' ');
  svg+=`<path data-target-curve="${key}" d="${path}" fill="none" stroke="${color}" stroke-width="1.7"/>`;
  if(key==='estimated_P2O5_pct'){
   if(threshold()<=maximum)svg+=`<line x1="${x(threshold())}" y1="${T}" x2="${x(threshold())}" y2="${B}" stroke="#c69b49" stroke-dasharray="4 5"/>`;
   for(const row of points.filter(r=>r.status==='extrapolation'&&r.estimated_P2O5_pct!=null))svg+=`<circle data-target-extrapolation cx="${x(row[key])}" cy="${y(row.depth_m)}" r="2.4" fill="#cf8c39"><title>Extrapolation U · ${format(row.depth_m)} m</title></circle>`;
  }
 }
 fields.forEach((field,i)=>curve(field.key,i,field.color));
 if(application.preview){
  for(let i=3;i<6;i++){
   const left=L+i*tw+7;
   svg+=`<g data-target-placeholder="${i}"><rect x="${left}" y="${T}" width="${tw-17}" height="${B-T}" fill="#f0f3ec"/><text x="${left+(tw-17)/2}" y="${(T+B)/2}" text-anchor="middle" font-size="13" fill="#839477">À calculer</text></g>`;
  }
  return svg+`<text transform="translate(17 ${(T+B)/2}) rotate(-90)" text-anchor="middle" font-size="12" fill="#7a906c">Profondeur appliquée du levé cible (m) ↓</text><text x="${L}" y="${H-57}" font-size="11" fill="#839477">K, U et Th : mesures du levé · les trois autres colonnes attendent l’application des modèles.</text></svg>`;
 }
 const rockLeft=L+3*tw+7;
 svg+=`<rect x="${rockLeft}" y="${T}" width="${tw-17}" height="${B-T}" fill="#f4f5f1"/>`;
 const unitWidth=tw-17;
 if(hasUnits())for(const layer of layers.units){
  const top=y(layer.top_m),height=y(layer.bottom_m)-top,center=rockLeft+unitWidth/2;
  const label=`Unité ${layer.number} · ${format(layer.top_m)}–${format(layer.bottom_m)} m · ${layer.reading_count} mesures`;
  svg+=`<g data-target-layer="${layer.number}"><title>${esc(label)}</title><rect x="${rockLeft}" y="${top}" width="${unitWidth}" height="${height}" fill="${layerColors[(layer.number-1)%layerColors.length]}" stroke="white" stroke-width="1.5"/>`;
  if(height>18)svg+=`<text x="${center}" y="${top+height/2+4}" text-anchor="middle" font-size="${height>35?14:11}" font-weight="600" fill="#355742">Unité ${layer.number}</text>`;
  svg+='</g>';
 }
 else svg+=`<text x="${rockLeft+unitWidth/2}" y="${(T+B)/2}" text-anchor="middle" font-size="12" fill="#839477">Unités indisponibles</text>`;
 curve('estimated_P2O5_pct',4,'#9672aa');
 const zoneLeft=L+5*tw+7;
 svg+=`<rect x="${zoneLeft}" y="${T}" width="${tw-17}" height="${B-T}" fill="#fafbf8"/>`;
 for(const band of bands(points,r=>r.estimated_P2O5_pct==null?null:r.estimated_P2O5_pct>=threshold())){
  if(band.value===false)continue;
  const height=Math.max(1,y(band.bottom_m)-y(band.top_m));
  svg+=`<rect data-target-zone="${band.value===true?'candidate':'unestimated'}" x="${zoneLeft}" y="${y(band.top_m)}" width="${tw-17}" height="${height}" fill="${band.value?'#e5c783':'#e3e7df'}"><title>${band.value?'Seuil atteint':'P₂O₅ non estimé'} · ${format(band.top_m)}–${format(band.bottom_m)} m</title></rect>`;
  if(band.value&&height>25)svg+=`<text x="${zoneLeft+7}" y="${y((band.top_m+band.bottom_m)/2)+4}" font-size="10" fill="#886c35">${format(band.top_m)}–${format(band.bottom_m)} m</text>`;
 }
 if(hasUnits()){
  const edges=[...new Set(layers.units.flatMap(layer=>[layer.top_m,layer.bottom_m]))].sort((a,b)=>a-b);
  for(const depth of edges){
   const yy=y(depth),labelY=depth===edges.at(-1)?yy-5:yy+12;
   svg+=`<g data-target-layer-boundary="${depth}"><line x1="${L}" y1="${yy}" x2="${rockLeft+tw-17}" y2="${yy}" stroke="#53745c" stroke-width="1" stroke-dasharray="6 4"/><text x="${rockLeft+unitWidth-3}" y="${labelY}" text-anchor="end" font-size="9" fill="#355742" stroke="white" stroke-width="3" paint-order="stroke">${format(depth)} m</text></g>`;
  }
 }
 svg+=`<text transform="translate(17 ${(T+B)/2}) rotate(-90)" text-anchor="middle" font-size="12" fill="#7a906c">Profondeur appliquée du levé cible (m) ↓</text><text x="${L}" y="${H-57}" font-size="11" fill="#839477">Couleurs : unités distinctes · pointillés : limites proposées · gris : P₂O₅ non estimé · or : seuil atteint</text><text x="${L}" y="${H-33}" font-size="11" fill="#839477">Unités à vérifier par le géologue ; P₂O₅ estimé par le modèle, sans mesure de laboratoire sur ce graphique.</text></svg>`;
 return svg;
}
function render(){
 const layerRows=layers?.units||[];
 $('#target-layer-note').textContent=layerRows.length?`${layerRows.length} unités · ${layers.source==='saved'?'limites enregistrées dans Geological units':'proposition automatique avec les réglages de Geological units'}. Un bloc numéroté par unité ; les pointillés reportent ses limites sur K/U/Th.`:'Les unités seront affichées lorsque les données K/U/Th permettront de proposer des limites.';
 const classes=model.lithology_model?.classes||[];
 const classList=counts=>Object.entries(counts).sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])).map(([name,count])=>`<span class="target-class-count"><i style="background:${palette[Math.max(0,classes.indexOf(name))%palette.length]}"></i>${context.esc(name)} : ${count}</span>`).join('');
 $('#target-layer-rows').innerHTML=layerRows.map(layer=>`<tr><td><i class="target-layer-swatch" style="background:${layerColors[(layer.number-1)%layerColors.length]}"></i>Unité ${layer.number}</td><td>${format(layer.top_m)}</td><td>${format(layer.bottom_m)}</td><td>${format(layer.thickness_m)}</td><td>${classList(layer.class_counts)||'Aucune mesure classée'}</td><td>${layer.predicted_count} / ${layer.reading_count} (${format(layer.coverage*100)} %)</td></tr>`).join('')||'<tr><td colspan="6" class="lab-empty">Pas de couches disponibles pour les mesures actuelles.</td></tr>';
 const enabled=valid()&&!application?.preview&&context.canExport?.()!==false;$('#phosphate-export-predictions').disabled=!enabled;$('#phosphate-export-depth').disabled=!enabled;
 $('#target-tracks-threshold').disabled=Boolean(application?.preview);
 if(application?.preview){
  $('#phosphate-application-origin').textContent='À calculer';
  $('#phosphate-application-summary').textContent=application.message;
  $('#phosphate-depth-plot').innerHTML=targetTracksSVG();
  $('#target-tracks-legend').innerHTML='';
  $('#target-tracks-help').textContent='Les courbes K/U/Th sont déjà visibles. Les prédictions seront affichées dans les trois colonnes de droite après le calcul.';
  $('#target-tracks-intervals').innerHTML='<tr><td colspan="6" class="lab-empty">Les intervalles apparaîtront après application des modèles au levé.</td></tr>';
  return;
 }
 if(!valid()){ $('#phosphate-depth-plot').innerHTML='';$('#target-tracks-intervals').innerHTML='';$('#phosphate-application-summary').textContent='Choisissez un seuil P₂O₅ entre 0 et 100 %.';return;}
 const points=rows(),intervals=candidates(points);
 $('#phosphate-application-origin').textContent=application.origin==='synthetic'?'SIMULATION':'EXPLORATOIRE';
 $('#phosphate-application-summary').textContent=`${application.log_id} · ${points.length} mesures · ${layerRows.length} unités proposées · ${application.counts.estimated||0} valeurs P₂O₅ estimées · ${application.counts.extrapolation||0} extrapolations · ${intervals.length} intervalle(s) au seuil de ${format(threshold())} %.`;
 $('#phosphate-depth-plot').innerHTML=targetTracksSVG();
 $('#target-tracks-legend').innerHTML='<span><i style="background:#dce8cc"></i>Couleurs : unités proposées</span><span><i style="background:#e3e7df"></i>P₂O₅ non estimé</span><span><i style="background:#e5c783"></i>Seuil atteint</span>';
 $('#target-tracks-intervals').innerHTML=intervals.map((band,i)=>`<tr><td>${i+1}</td><td>${format(band.top_m)}</td><td>${format(band.bottom_m)}</td><td>${format(band.bottom_m-band.top_m)}</td><td>${format(band.peak)}</td><td>${band.readings}</td></tr>`).join('')||'<tr><td colspan="6" class="lab-empty">Aucun intervalle estimé n’atteint le seuil choisi.</td></tr>';
 const pReasons={quality_excluded:'exclues par le contrôle qualité',outside_training_range:'hors plage U apprise',outside_physical_range:'hors plage physique 0–100 %',invalid_uranium:'U manquant ou invalide'};
 const missingP=Object.entries(application.counts).filter(([key])=>pReasons[key]).map(([key,count])=>`${count} ${pReasons[key]}`);
 $('#target-tracks-help').textContent=`P₂O₅ non estimé : ${missingP.join(' · ')||'aucun'}. Les courbes K/U/Th gardent les mesures affichables, même si leurs prédictions sont exclues. Les couleurs des unités distinguent les intervalles proposés, sans identifier la roche. Dans la colonne des intervalles phosphatés, le blanc signifie seuil non atteint ou absence de mesures ; le gris indique une valeur non estimée. Ces zones ne prouvent pas l’absence de phosphate. Les intervalles sont des supports de mesures, pas des épaisseurs géologiques confirmées.`;
}
export function renderTargetTracks(value,fittedModel,message='Application du modèle entraîné au levé…',savedThreshold=5,layerView=null){
 model=fittedModel||{source_log_ids:[]};
 layers=value?layerView:null;
 const dataset=context.getDataset();
 if(value)application=value;
 else{
  const depths=[...new Set(dataset.processed.map(r=>r.depth_m))].sort((a,b)=>a-b);
  const steps=depths.slice(1).map((d,i)=>d-depths[i]).filter(d=>d>1e-9).sort((a,b)=>a-b),mid=Math.floor(steps.length/2);
  const step=steps.length?(steps.length%2?steps[mid]:(steps[mid-1]+steps[mid])/2):0;
  application={preview:true,message,at:`preview-${dataset.history.length}`,log_id:dataset.metadata.hole_id,options:{threshold_pct:savedThreshold},
               nominal_step_m:step,rows:dataset.processed,counts:{}};
 }
 const key=`${context.getDataset().id}:${application.at}`;
 if(stamp!==key){stamp=key;$('#target-tracks-threshold').value=application.options.threshold_pct??5;}
 render();
}
export function initializeTargetTracks(options){
 context=options;
 $('#target-tracks-threshold').addEventListener('input',render);
 $('#phosphate-export-predictions').addEventListener('click',()=>{
  if(!valid()||application.preview||context.canExport?.()===false)return;
  const query=new URLSearchParams({threshold:String(threshold())});
  const a=document.createElement('a');a.href=`/api/datasets/${context.getDataset().id}/export/predictions?${query}`;a.download='';a.click();
 });
}
