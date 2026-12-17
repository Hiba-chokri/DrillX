const $=selector=>document.querySelector(selector);
const palette=['#e5d5b6','#d5e0b8','#c8dfe3','#e5c4ad','#d8cbe5','#c2d9c7','#e8d5a8','#c6d5eb'];
let context,model,current=false,modelId=null;
const statusText={predicted:'Hypothèse lithologique',outside_training_range:'Hors plage apprise',missing_K_U_Th:'K, U ou Th manquant',ambiguous:'Signatures ambiguës',model_unavailable:'Modèle lithologique indisponible'};
export const lithologyStatus=status=>statusText[status]||'À réajuster';
const format=value=>Number(value).toLocaleString('fr-FR',{maximumFractionDigits:3});
const threshold=()=>Number($('#calibration-tracks-threshold').value);
const validThreshold=()=>$('#calibration-tracks-threshold').checkValidity();
const rows=()=>model.points.filter(r=>r.hole_id.toLowerCase()===$('#calibration-tracks-log').value.toLowerCase()).slice().sort((a,b)=>a.depth_m-b.depth_m);
function groups(points,key){
 const result=[];
 for(const row of points){
  const value=key(row),last=result.at(-1);
  if(last&&last.value===value&&row.from_m<=last.bottom+1e-9&&row.to_m>row.from_m&&last.bottom>last.top)last.bottom=Math.max(last.bottom,row.to_m);
  else result.push({value,top:row.from_m,bottom:row.to_m});
 }
 return result;
}
function svg(){
 const points=rows();if(!points.length)return '';
 const classes=model.lithology_model?.classes||[],colors=Object.fromEntries(classes.map((name,i)=>[name,palette[i%palette.length]]));
 const W=1050,H=850,L=75,R=1000,T=115,B=775,tw=(R-L)/3;
 let low=Math.min(...points.map(r=>r.from_m)),high=Math.max(...points.map(r=>r.to_m));if(high===low)high=low+1;
 const y=depth=>T+(depth-low)/(high-low)*(B-T),esc=context.esc;
 const origin=model.origin==='synthetic'?'SIMULATION':'EXPLORATOIRE';
 let result=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="Lithologie prédite, courbe P2O5 et intervalles potentiellement phosphatés" style="font-family:Inter,Arial,sans-serif"><rect width="${W}" height="${H}" fill="white"/><text x="${L}" y="26" font-size="15" fill="#365d49">${origin} · profondeurs du classeur · levé ${esc($('#calibration-tracks-log').value)}</text><text x="${L}" y="48" font-size="10" fill="#85967b">Seuil P₂O₅ estimé ≥ ${format(threshold())} % · hypothèses à vérifier · blancs et gris : valeurs non estimées</text>`;
 for(let i=0;i<=10;i++){
  const d=low+(high-low)*i/10;
  result+=`<line x1="${L}" y1="${y(d)}" x2="${R}" y2="${y(d)}" stroke="#e8ede3"/><text x="${L-12}" y="${y(d)+4}" text-anchor="end" font-size="11" fill="#839276">${format(d)}</text>`;
 }
 ['Lithologie prédite','P₂O₅ estimé / référence (%)','Zones potentiellement phosphatées'].forEach((name,i)=>{
  const left=L+tw*i+8;
  result+=`<rect x="${left}" y="65" width="${tw-20}" height="38" rx="3" fill="#eef3e8"/><text x="${left+10}" y="88" font-size="${i===2?11:12}" fill="#55764d">${name}</text>`;
 });
 const lithLeft=L+8,lithWidth=tw-20;
 for(const group of groups(points,r=>r.predicted_lithology||null)){
  const height=Math.max(1,y(group.bottom)-y(group.top));
  result+=`<rect data-lithology-band="${esc(group.value||'indeterminate')}" x="${lithLeft}" y="${y(group.top)}" width="${lithWidth}" height="${height}" fill="${colors[group.value]||'#e6e9e3'}"><title>${esc(group.value||'Indéterminée')} · ${format(group.top)}–${format(group.bottom)} m</title></rect>`;
  if(height>24)result+=`<text x="${lithLeft+8}" y="${y((group.top+group.bottom)/2)+4}" font-size="11" fill="#47614c">${esc(group.value||'Indéterminée')}</text>`;
 }
 const pLeft=L+tw+12,pRight=L+2*tw-16;
 const maximum=Math.max(1,...points.flatMap(r=>[r.P2O5_pct,r.profile_P2O5_pct]).filter(v=>typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=100))*1.05;
 const x=value=>pLeft+value/maximum*(pRight-pLeft);
 for(let i=0;i<=4;i++)result+=`<line x1="${x(maximum*i/4)}" y1="${T}" x2="${x(maximum*i/4)}" y2="${B}" stroke="#eef1e8"/><text x="${x(maximum*i/4)}" y="110" font-size="9" text-anchor="middle" fill="#89977c">${format(maximum*i/4)}</text>`;
 if(threshold()<=maximum)result+=`<line x1="${x(threshold())}" y1="${T}" x2="${x(threshold())}" y2="${B}" stroke="#c39a47" stroke-dasharray="3 5"/>`;
 const steps=points.slice(1).map((r,i)=>r.depth_m-points[i].depth_m).filter(d=>d>0).sort((a,b)=>a-b),step=steps[Math.floor(steps.length/2)]||0;
 for(const [key,color,dash] of [['P2O5_pct','#99a7b0','5 4'],['profile_P2O5_pct','#597f58','']]){
  let previous=null,started=false;
  const path=points.map(row=>{
   const value=row[key];if(typeof value!=='number'||!Number.isFinite(value)||value<0||value>100){started=false;previous=null;return '';}
   if(previous&&(row.depth_m-previous.depth_m>1.5*step+1e-9||row.kind==='interval'&&previous.kind==='interval'&&row.from_m>previous.to_m+1e-9))started=false;
   const part=`${started?'L':'M'}${x(value).toFixed(2)},${y(row.depth_m).toFixed(2)}`;previous=row;started=true;return part;
  }).join(' ');
  result+=`<path data-source-curve="${key}" d="${path}" fill="none" stroke="${color}" stroke-width="1.8" stroke-dasharray="${dash}"/>`;
 }
 const zoneLeft=L+2*tw+8;
 for(const group of groups(points,r=>r.profile_P2O5_pct==null?null:r.profile_P2O5_pct>=threshold())){
  const height=Math.max(1,y(group.bottom)-y(group.top));
  if(group.value===false)continue;
  result+=`<rect data-phosphate-zone="${group.value===true?'candidate':'unestimated'}" x="${zoneLeft}" y="${y(group.top)}" width="${tw-20}" height="${height}" fill="${group.value?'#e5c784':'#e6e9e3'}"><title>${group.value?'P₂O₅ estimé ≥ '+format(threshold())+' %':'Non estimé'} · ${format(group.top)}–${format(group.bottom)} m</title></rect>`;
  if(group.value&&height>24)result+=`<text x="${zoneLeft+10}" y="${y((group.top+group.bottom)/2)+4}" font-size="11" fill="#896f37">${format(group.top)}–${format(group.bottom)} m</text>`;
 }
 result+=`<text transform="translate(18 ${(T+B)/2}) rotate(-90)" text-anchor="middle" font-size="12" fill="#7a8e6e">Profondeur du classeur (m) ↓</text><text x="${L}" y="810" font-size="10" fill="#87967b">Pointillés gris : P₂O₅ de référence · vert : estimation · or : seuil exploratoire atteint</text><text x="${L}" y="830" font-size="10" fill="#87967b">Ces prédictions restent des hypothèses ; elles ne remplacent pas les observations et analyses de laboratoire.</text></svg>`;
 return result;
}
function render(){
 if(!model)return;
 const valid=current&&validThreshold()&&model.points.some(r=>'profile_status' in r);
 $('#calibration-tracks-csv').disabled=!valid;$('#calibration-tracks-svg').disabled=!valid;
 $('#calibration-tracks-origin').textContent=model.origin==='synthetic'?'SIMULATION':'EXPLORATOIRE';
 if(!valid){$('#calibration-tracks-plot').innerHTML='';$('#calibration-tracks-metrics').textContent='';$('#calibration-tracks-legend').innerHTML='';$('#calibration-tracks-summary').textContent=!validThreshold()?'Choisissez un seuil entre 0 et 100 %.':'Réajustez les modèles pour afficher des profils courants.';return;}
 const classifier=model.lithology_model;
 const metrics=classifier?.test_metrics;
 $('#calibration-tracks-metrics').textContent=classifier?.status==='fitted'?`Lithologie : classification de K, U et Th, sans utiliser le P₂O₅ ni la profondeur. Test : ${metrics.n} échantillons · ${metrics.accuracy==null?'score non disponible':format(metrics.accuracy*100)+' % correctement classés (indéterminés inclus dans les erreurs)'}. Classes présentes au test : ${Object.keys(metrics.per_class).join(', ')||'aucune'}.${metrics.unseen_classes.length?' Classes absentes de l’apprentissage : '+metrics.unseen_classes.join(', ')+'.':''} Ce score ne valide pas un autre site.`:classifier?.reason||'Réajustez pour calculer la lithologie.';
 $('#calibration-tracks-plot').innerHTML=svg();
 const classes=classifier?.classes||[];
 $('#calibration-tracks-legend').innerHTML=classes.map((name,i)=>`<span><i style="background:${palette[i%palette.length]}"></i>${context.esc(name)}</span>`).join('')+'<span><i style="background:#e6e9e3"></i>Indéterminé / non estimé</span>';
 const points=rows(),candidates=groups(points,r=>r.profile_P2O5_pct!=null&&r.profile_P2O5_pct>=threshold()).filter(g=>g.value);
 const unknown=points.filter(r=>r.profile_P2O5_pct==null).length;
 $('#calibration-tracks-summary').textContent=`${points.length} profondeurs du classeur · ${candidates.length} intervalle(s) atteignant le seuil de ${format(threshold())} % · ${unknown} valeurs P₂O₅ non estimées (hors plage apprise ou physique). Les zones blanches sont sous le seuil ; elles ne prouvent pas l’absence de phosphate. Lithologie : gris = ${Object.values(statusText).slice(1).join(', ').toLowerCase()}.`;
}
export function renderCalibrationTracks(value,isCurrent){
 model=value;current=isCurrent;
 if(modelId!==model.id){
  modelId=model.id;
  $('#calibration-tracks-log').innerHTML=model.source_log_ids.map(name=>`<option value="${context.esc(name)}">${context.esc(name)}</option>`).join('');
 }
 render();
}
export function initializeCalibrationTracks(options){
 context=options;
 $('#calibration-tracks-threshold').addEventListener('input',render);
 $('#calibration-tracks-log').addEventListener('change',render);
 $('#calibration-tracks-csv').addEventListener('click',()=>{
  if(!current||!validThreshold())return;
  const query=new URLSearchParams({threshold:String(threshold()),log_id:$('#calibration-tracks-log').value});
  const a=document.createElement('a');a.href=`/api/datasets/${context.getDataset().id}/export/sourceprofile?${query}`;a.download='';a.click();
 });
 $('#calibration-tracks-svg').addEventListener('click',()=>{
  if(!current||!validThreshold())return;
  const url=URL.createObjectURL(new Blob([svg()],{type:'image/svg+xml;charset=utf-8'})),a=document.createElement('a');a.href=url;a.download='lithologie_P2O5_intervalles.svg';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 });
}
