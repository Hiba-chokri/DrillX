const $=selector=>document.querySelector(selector);
let context;
const state={id:null,data:null,reload:true,request:0,file:null,preview:null,configDirty:false,reviewDirty:false,page:0};
const endpoint=()=>`/api/datasets/${context.getDataset().id}/phosphate`;
const roles={train:'Apprentissage',test:'Test réservé',buffer:'Zone tampon'};
const roleColors={train:'#5c8ead',test:'#c48a43',buffer:'#a7afa4'};
const originText=origin=>origin==='synthetic'?'SIMULATION':'LABORATOIRE';
const originBadge=origin=>`<span class="badge ${origin==='synthetic'?'amber':'green'}">${originText(origin)}</span>`;
const wrongVersion=()=>state.data&&state.data.processing_revision!==context.getDataset().history.length;
const usable=()=>Boolean(state.data?.model&&!state.data.model_stale&&!wrongVersion()&&!state.configDirty);
function download(kind){const a=document.createElement('a');a.href=`/api/datasets/${context.getDataset().id}/export/${kind}`;a.download='';a.click();}
function saveSVG(svg,name){const blob=new Blob([svg],{type:'image/svg+xml;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
function resetPreview(){state.file=null;state.preview=null;$('#phosphate-import-preview').hidden=true;}
function sourceControls(){
 const source=$('#phosphate-source').value,origin=$('#phosphate-origin').value,entry=state.data?.available[source]?.[origin]||{count:0,log_ids:[]};
 const file=source==='file_columns';$('#phosphate-gamma-confirm-label').hidden=!file;$('#phosphate-gamma-confirm').disabled=!file;$('#phosphate-gamma-confirm').required=file;
 const select=$('#phosphate-test-log'),previous=select.value;
 select.innerHTML=entry.log_ids.map(log=>`<option value="${context.esc(log)}">${context.esc(log)}</option>`).join('');
 if(entry.log_ids.includes(previous))select.value=previous;
 const validation=$('#phosphate-validation');
 validation.querySelector('[value="log_holdout"]').disabled=entry.log_ids.length<2;
 validation.querySelector('[value="depth_block"]').disabled=entry.log_ids.length>1;
 if(entry.log_ids.length>1&&validation.value==='depth_block')validation.value='log_holdout';
 if(entry.log_ids.length<2&&validation.value==='log_holdout')validation.value='depth_block';
 const blocks=validation.value==='depth_block';$('#phosphate-block-controls').hidden=!blocks;$('#phosphate-log-controls').hidden=blocks;
 $('#phosphate-buffer').disabled=!blocks;$('#phosphate-test-block').disabled=!blocks;select.disabled=blocks;
 $('#phosphate-available').textContent=`${entry.count} couples utilisables · ${originText(origin)}${entry.log_ids.length?` · levé(s) ${entry.log_ids.join(', ')}`:''}.`;
 $('#phosphate-fit').disabled=!state.data||wrongVersion()||entry.count<20;
}
function syncSettings(config){
 $('#phosphate-source').value=config.source;$('#phosphate-origin').value=config.origin;$('#phosphate-validation').value=config.validation;$('#phosphate-test-block').value=config.test_block;$('#phosphate-buffer').value=config.buffer_m;$('#phosphate-gamma-confirm').checked=config.confirm_source_gamma;
 sourceControls();if(config.test_log_id)$('#phosphate-test-log').value=config.test_log_id;
}
function scatterSVG(){
 const model=state.data?.model;if(!model)return '';
 const W=950,H=510,L=70,R=910,T=75,B=445;
 const points=model.points,shown=points.length<=2000?points:points.filter((_,i)=>i%Math.ceil(points.length/2000)===0);
 const maxU=Math.max(1,...points.map(p=>p.U_ppm))*1.05,maxP=Math.max(1,...points.map(p=>p.P2O5_pct))*1.1;
 const x=value=>L+value/maxU*(R-L),y=value=>B-value/maxP*(B-T);
 let svg=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="Relation U P2O5 avec apprentissage et test séparés" style="font-family:Inter,Arial,sans-serif"><rect width="${W}" height="${H}" fill="white"/><text x="${L}" y="25" font-size="15" fill="#365e4a">${originText(model.origin)} · calibration ${context.esc(model.source_log_ids.join(', '))}</text><text x="${L}" y="46" font-size="10" fill="#88997c">Droite ajustée uniquement sur l’apprentissage · ${points.length} couples${shown.length<points.length?' · affichage échantillonné':''} · modèle exploratoire</text><defs><clipPath id="phosphate-scatter-clip"><rect x="${L}" y="${T}" width="${R-L}" height="${B-T}"/></clipPath></defs>`;
 for(let i=0;i<=5;i++){
  const xx=L+(R-L)*i/5,yy=T+(B-T)*i/5;
  svg+=`<line x1="${xx}" y1="${T}" x2="${xx}" y2="${B}" stroke="#eef1e8"/><text x="${xx}" y="${B+20}" text-anchor="middle" font-size="11" fill="#8a997d">${context.fmt(maxU*i/5,1)}</text><line x1="${L}" y1="${yy}" x2="${R}" y2="${yy}" stroke="#eef1e8"/><text x="${L-12}" y="${yy+4}" text-anchor="end" font-size="11" fill="#8a997d">${context.fmt(maxP*(1-i/5),1)}</text>`;
 }
 const [u0,u1]=model.training_U_range;
 svg+=`<line data-phosphate-regression x1="${x(u0)}" y1="${y(model.slope*u0+model.intercept)}" x2="${x(u1)}" y2="${y(model.slope*u1+model.intercept)}" stroke="#477252" stroke-width="2" clip-path="url(#phosphate-scatter-clip)"/>`;
 for(const p of shown)svg+=`<circle data-phosphate-point="${p.split}" cx="${x(p.U_ppm)}" cy="${y(p.P2O5_pct)}" r="${p.split==='test'?3.4:2.7}" fill="${roleColors[p.split]}" opacity="${p.split==='buffer'?.55:.8}"><title>${context.esc(p.sample_id)} · ${roles[p.split]} · U ${context.fmt(p.U_ppm,3)} ppm · P₂O₅ ${context.fmt(p.P2O5_pct,3)} %</title></circle>`;
 svg+=`<text x="${(L+R)/2}" y="${H-17}" text-anchor="middle" font-size="12" fill="#6c855d">U gamma (ppm)</text><text transform="translate(18 ${(T+B)/2}) rotate(-90)" text-anchor="middle" font-size="12" fill="#6c855d">P₂O₅ de référence (% massique)</text></svg>`;
 return svg;
}
function depthSVG(){
 const application=state.data?.application;if(!application)return '';
 const rows=application.rows.slice().sort((a,b)=>a.depth_m-b.depth_m),W=930,H=650,L=75,T=92,B=595,R=885;
 let low=Math.min(...rows.map(r=>r.depth_m)),high=Math.max(...rows.map(r=>r.depth_m));if(low===high)high=low+1;
 const y=d=>T+(d-low)/(high-low)*(B-T),tw=(R-L)/2;
 const diffs=rows.slice(1).map((r,i)=>r.depth_m-rows[i].depth_m).filter(d=>d>1e-9).sort((a,b)=>a-b);const step=diffs.length?diffs[Math.floor(diffs.length/2)]:0;
 let svg=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" role="img" aria-label="Profils uranium et phosphate estimé" style="font-family:Inter,Arial,sans-serif"><rect width="${W}" height="${H}" fill="white"/><text x="${L}" y="25" font-size="15" fill="#385e4a">${originText(application.origin)} · application au levé ${context.esc(application.log_id)}</text><text x="${L}" y="46" font-size="10" fill="#8c997e">Calibration ${context.esc(state.data.model.source_log_ids.join(', '))} · estimation exploratoire · blancs : valeurs exclues</text>`;
 for(let i=0;i<=7;i++){const d=low+(high-low)*i/7;svg+=`<line x1="${L}" y1="${y(d)}" x2="${R}" y2="${y(d)}" stroke="#e9eee4"/><text x="${L-12}" y="${y(d)+4}" text-anchor="end" font-size="11" fill="#89997d">${context.fmt(d,2)}</text>`;}
 [{key:'U_ppm',name:'U gamma (ppm)',color:'#5a9269'},{key:'estimated_P2O5_pct',name:'P₂O₅ estimé (%)',color:'#9978ac'}].forEach((field,index)=>{
  const left=L+tw*index+12,right=L+tw*(index+1)-18,max=Math.max(1,...rows.map(r=>r[field.key]).filter(v=>v!==null&&Number.isFinite(v))),x=v=>left+(v/max)*(right-left);
  svg+=`<rect x="${left}" y="58" width="${right-left}" height="28" rx="3" fill="${field.color}15"/><text x="${left+10}" y="77" font-size="12" fill="${field.color}">${field.name} · 0–${context.fmt(max,1)}</text>`;
  for(let j=0;j<=4;j++)svg+=`<line x1="${left+(right-left)*j/4}" y1="${T}" x2="${left+(right-left)*j/4}" y2="${B}" stroke="#f1f3ed"/>`;
  let started=false,previous=null;
  const path=rows.map(r=>{const v=r[field.key];if(v===null||!Number.isFinite(v)||v<0){started=false;return '';}
   if(previous!==null&&step&&r.depth_m-previous>1.5*step+1e-9)started=false;
   const p=`${started?'L':'M'}${x(v).toFixed(2)},${y(r.depth_m).toFixed(2)}`;started=true;previous=r.depth_m;return p;}).join(' ');
  svg+=`<path data-phosphate-depth-curve="${field.key}" d="${path}" fill="none" stroke="${field.color}" stroke-width="1.7"/>`;
  if(index===1)for(const r of rows.filter(r=>r.status==='extrapolation'))svg+=`<circle cx="${x(r[field.key])}" cy="${y(r.depth_m)}" r="3" fill="#c18b43"><title>Extrapolation</title></circle>`;
 });
 return svg+`<text transform="translate(17 ${(T+B)/2}) rotate(-90)" text-anchor="middle" font-size="12" fill="#829675">Profondeur appliquée (m) ↓</text><text x="${L}" y="630" font-size="10" fill="#89997d">Aucune teneur de laboratoire n’est remplacée. Les extrapolations affichées sont marquées en orange.</text></svg>`;
}
function renderTable(){
 const model=state.data?.model;if(!model)return;
 const filter=$('#phosphate-table-filter').value,rows=model.points.filter(p=>filter==='all'||p.split===filter),pages=Math.max(1,Math.ceil(rows.length/25));state.page=Math.min(state.page,pages-1);
 $('#phosphate-table-body').innerHTML=rows.slice(state.page*25,(state.page+1)*25).map(row=>`<tr><td>${context.esc(row.sample_id)}<small>${context.esc(row.hole_id)}</small></td><td>${context.fmt(row.depth_m,3)}</td><td>${context.fmt(row.U_ppm,3)}</td><td>${context.fmt(row.P2O5_pct,3)}</td><td>${context.fmt(row.estimated_P2O5_pct,3)}</td><td>${context.fmt(row.residual,3)}</td><td><span class="phosphate-role ${row.split}">${roles[row.split]}</span></td><td>${originBadge(row.origin)}</td></tr>`).join('');
 $('#phosphate-page-label').textContent=`Page ${state.page+1} / ${pages} · ${rows.length} couples`;$('#phosphate-previous').disabled=state.page===0;$('#phosphate-next').disabled=state.page>=pages-1;
}
function render(){
 const data=state.data,model=data?.model,application=data?.application;
 sourceControls();
 $('#phosphate-results').hidden=!model;
 $('#phosphate-calibration-summary').textContent=data?.calibration.count?`${data.calibration.count} couples importés · ${data.calibration.log_ids.join(', ')} · ${data.calibration.origins.synthetic} simulés · ${data.calibration.origins.laboratory} de laboratoire. Source : ${data.calibration.source.source_file}.`:'Aucun tableau de calibration importé. Vous pouvez utiliser des analyses associées au levé ou l’exemple simulé.';
 $('#phosphate-status').textContent=wrongVersion()?'Levé à recharger':!model?'À ajuster':data.model_stale?'À réajuster':state.configDirty?'Paramètres non appliqués':`${originText(model.origin)} · ${model.review?'appariement revu':'exploratoire'}`;
 $('#phosphate-status').className='badge '+(model?.origin==='synthetic'?'amber':'neutral');
 if(!model)return;
 const test=model.test_metrics,train=model.training_metrics;
 $('#phosphate-metrics').innerHTML=[['Apprentissage / test',`${train.n} / ${test.n}`,`${model.buffer_count} couples hors apprentissage (tampon / chevauchement)`],['MAE du test',context.fmt(test.mae,3),'Points de P₂O₅ · erreur absolue moyenne'],['RMSE du test',context.fmt(test.rmse,3),'Points de P₂O₅ · sensible aux grandes erreurs'],['R² du test',context.fmt(test.r2,3),'Score explicatif sur les données réservées']].map(([title,value,help])=>`<div class="metric-card"><span>${title}</span><strong>${value}</strong><small>${help}</small></div>`).join('');
 $('#phosphate-equation').textContent=`P₂O₅ estimé (%) = ${context.fmt(model.slope,6)} × U (ppm) ${model.intercept>=0?'+':'−'} ${context.fmt(Math.abs(model.intercept),6)} · U appris : ${context.fmt(model.training_U_range[0],3)}–${context.fmt(model.training_U_range[1],3)} ppm`;
 $('#phosphate-warning').textContent=wrongVersion()?'Le levé a changé dans une autre session. Rechargez la page.':data.model_stale?'Les données de calibration ont changé. Réajustez le modèle ; les anciens résultats ne sont plus courants.':state.configDirty?'Paramètres modifiés : les résultats affichés correspondent au dernier modèle enregistré. Ajustez à nouveau pour appliquer les nouveaux paramètres.':model.origin==='synthetic'?'DÉMONSTRATION SUR DONNÉES SIMULÉES. Les scores décrivent cet exemple ; ils ne valident pas une prédiction réelle sur S5 ou S10.':model.settings.validation==='depth_block'?'Modèle exploratoire : le test porte sur un bloc du même levé. Une validation sur des mesures indépendantes reste nécessaire.':'Modèle exploratoire testé sur un levé réservé. Vérifiez aussi la comparabilité du site, des mesures et des conditions géologiques.';
 $('#phosphate-scatter').innerHTML=scatterSVG();
 $('#phosphate-review').disabled=!usable();$('#phosphate-apply').disabled=!usable()||!model.review;
 $('#phosphate-export-evaluation').disabled=!usable();$('#phosphate-export-scatter').disabled=!usable();
 $('#phosphate-review-details').textContent=model.review?`Appariement déclaré revu par ${model.review.reviewer} · ${new Date(model.review.at).toLocaleString('fr-FR')}${model.review.note?` · ${model.review.note}`:''}. Cette revue ne certifie pas la précision prédictive.`:'La revue est nécessaire avant l’application exploratoire au levé.';
 $('#phosphate-application-context').textContent=`Levé cible : ${context.getDataset().metadata.filename}. Calibration : ${model.source_log_ids.join(', ')}. ${model.origin==='synthetic'?'L’affichage restera étiqueté SIMULATION.':'Vérifiez que la calibration est applicable à ce levé.'}`;
 $('#phosphate-apply').textContent=model.origin==='synthetic'?'Afficher la démonstration sur le levé':'Afficher l’estimation exploratoire';
 const showApplication=Boolean(application&&!data.application_stale&&usable());$('#phosphate-application-section').hidden=!showApplication;
 if(showApplication){
  const statuses={estimated:'estimées',extrapolation:'extrapolations',quality_excluded:'exclues (qualité)',outside_training_range:'hors plage U apprise',outside_physical_range:'hors plage physique 0–100 %',invalid_uranium:'U manquant / invalide'};
  $('#phosphate-application-origin').textContent=originText(application.origin)+' · EXPLORATOIRE';
  $('#phosphate-application-summary').textContent=Object.entries(application.counts).map(([key,count])=>`${count} ${statuses[key]}`).join(' · ');
  $('#phosphate-depth-plot').innerHTML=depthSVG();
 }else if(application&&data.application_stale)$('#phosphate-application-context').textContent+=' Les données ont changé : confirmez à nouveau la pertinence de la calibration et recalculez l’affichage.';
 renderTable();
}
function accept(data,resetConfig=false){
 state.data=data;state.reload=false;
 if(resetConfig||!state.configDirty){
  state.configDirty=false;
  if(data.model)syncSettings(data.model.settings);else sourceControls();
 }
 if(data.model?.review&&!state.reviewDirty){$('#phosphate-reviewer').value=data.model.review.reviewer;$('#phosphate-review-note').value=data.model.review.note;}
 if(data.application_stale)$('#phosphate-application-confirm').checked=false;
 render();
}
async function send(operation,values){
 if(!state.data)return null;
 state.request++;
 return context.busy(operation==='fit'?'Ajustement de la droite et évaluation hors apprentissage…':'Enregistrement de l’analyse U–P₂O₅…',()=>context.api(endpoint(),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({operation,expected_revision:state.data.revision,expected_processing_revision:state.data.processing_revision,expected_laboratory_revision:state.data.laboratory_revision,...values})}));
}
function importQuery(commit){const query=new URLSearchParams({filename:state.file.name,origin:$('#phosphate-import-origin').value,use_current_log:String($('#phosphate-use-current-log').checked),commit:String(commit)});if(commit){query.set('expected_revision',state.data.revision);query.set('expected_processing_revision',state.data.processing_revision);}return query;}
async function previewFile(file){
 if(!file||!state.data)return;
 if(file.size>10*1024*1024){context.toast('Choisissez un fichier de moins de 10 Mo.',true);return;}
 resetPreview();state.file=file;
 const preview=await context.busy('Lecture des couples U gamma et P₂O₅…',async()=>context.api(endpoint()+'/import?'+importQuery(false),{method:'POST',body:await file.arrayBuffer()}));
 if(!preview){resetPreview();return;}
 state.preview=preview;
 $('#phosphate-import-summary').textContent=`${preview.count} couples · levé(s) ${preview.log_ids.join(', ')} · ${preview.origins.synthetic} simulés · ${preview.origins.laboratory} de laboratoire. Source : ${preview.source.source_file}.`;
 $('#phosphate-import-body').innerHTML=preview.rows.map(row=>`<tr><td>${context.esc(row.sample_id)}<small>${context.esc(row.hole_id)}</small></td><td>${context.fmt(row.gamma_depth_m??(row.from_m+row.to_m)/2,3)}</td><td>${context.fmt(row.gamma_U_ppm,3)}</td><td>${context.fmt(row.P2O5_pct,3)}</td><td>${originBadge(row.origin)}</td></tr>`).join('');
 $('#phosphate-import-preview').hidden=false;
}
export async function openPhosphate(force=false){
 const dataset=context.getDataset();if(!dataset)return;
 if(state.id!==dataset.id){
  state.id=dataset.id;state.data=null;state.reload=true;state.configDirty=false;state.reviewDirty=false;state.page=0;
  for(const selector of ['#phosphate-import-form','#phosphate-fit-form','#phosphate-review-form','#phosphate-apply-form'])$(selector).reset();resetPreview();
 }
 $('#phosphate-context').textContent=`Levé actif : ${dataset.metadata.filename} · les couples importés conservent leur propre identifiant de levé.`;
 if(!force&&!state.reload&&state.data){render();return;}
 render();const request=++state.request,id=dataset.id;$('#phosphate-load-status').textContent='Chargement du modèle et des sources de calibration…';
 try{const data=await context.api(`/api/datasets/${id}/phosphate`);if(request!==state.request||context.getDataset().id!==id)return;accept(data);$('#phosphate-load-status').textContent='';}
 catch(error){if(request===state.request)$('#phosphate-load-status').textContent=error.message;}
}
export function phosphateDatasetChanged(){state.reload=true;}
export function initializePhosphate(options){
 context=options;
 $('#phosphate-import-form').addEventListener('submit',event=>{event.preventDefault();if(event.currentTarget.reportValidity())previewFile($('#phosphate-file').files[0]);});
 for(const selector of ['#phosphate-file','#phosphate-import-origin','#phosphate-use-current-log'])$(selector).addEventListener('change',resetPreview);
 $('#phosphate-cancel-import').addEventListener('click',resetPreview);
 $('#phosphate-confirm-import').addEventListener('click',async()=>{
  if(!state.file||!state.preview)return;
  const file=state.file;
  const data=await context.busy('Enregistrement de la calibration…',async()=>context.api(endpoint()+'/import?'+importQuery(true),{method:'POST',body:await file.arrayBuffer()}));
  if(data){resetPreview();$('#phosphate-import-form').reset();$('#phosphate-source').value='file_columns';$('#phosphate-origin').value=data.calibration.origins.laboratory?'laboratory':'synthetic';$('#phosphate-gamma-confirm').checked=false;$('#phosphate-application-confirm').checked=false;state.configDirty=false;state.reviewDirty=false;accept(data,true);context.toast('Calibration importée. Confirmez la provenance de l’U puis ajustez la relation.');}
 });
 $('#phosphate-demo').addEventListener('click',async()=>{
  const file=await context.busy('Ouverture de l’exemple F1 simulé…',async()=>{const response=await fetch('/api/phosphate-example');if(!response.ok)throw new Error('Exemple indisponible. Importez votre classeur.');return new File([await response.blob()],'F1_UP_paired_gamma_P2O5_synthetic.csv',{type:'text/csv'});});
  if(file){const files=new DataTransfer();files.items.add(file);$('#phosphate-file').files=files.files;await previewFile(file);}
 });
 $('#phosphate-open-lab').addEventListener('click',context.openLaboratory);
 $('#phosphate-fit-form').addEventListener('input',()=>{state.configDirty=true;render();});
 $('#phosphate-fit-form').addEventListener('change',()=>{state.configDirty=true;render();});
 $('#phosphate-fit-form').addEventListener('submit',async event=>{
  event.preventDefault();if(!event.currentTarget.reportValidity())return;
  const settings={source:$('#phosphate-source').value,origin:$('#phosphate-origin').value,validation:$('#phosphate-validation').value,test_block:Number($('#phosphate-test-block').value),test_log_id:$('#phosphate-test-log').value,buffer_m:Number($('#phosphate-buffer').value),confirm_source_gamma:$('#phosphate-gamma-confirm').checked};
  const data=await send('fit',{settings});if(data){state.configDirty=false;state.reviewDirty=false;state.page=0;$('#phosphate-review-note').value='';$('#phosphate-pairing-confirm').checked=false;$('#phosphate-application-confirm').checked=false;accept(data,true);context.toast('Relation ajustée ; les scores affichés utilisent uniquement les échantillons de test réservés.');}
 });
 $('#phosphate-review-form').addEventListener('input',()=>state.reviewDirty=true);
 $('#phosphate-review-form').addEventListener('submit',async event=>{
  event.preventDefault();if(!event.currentTarget.reportValidity())return;
  const data=await send('review',{reviewer:$('#phosphate-reviewer').value,note:$('#phosphate-review-note').value,confirm_pairing:$('#phosphate-pairing-confirm').checked});if(data){state.reviewDirty=false;accept(data);context.toast('Revue de l’appariement enregistrée. La validité prédictive reste à évaluer.');}
 });
 $('#phosphate-apply-form').addEventListener('submit',async event=>{
  event.preventDefault();if(!event.currentTarget.reportValidity())return;
  const data=await send('apply',{confirm_application:$('#phosphate-application-confirm').checked,exclude_flagged:$('#phosphate-exclude-flagged').checked,allow_extrapolation:$('#phosphate-extrapolate').checked});if(data){accept(data);context.toast('Affichage exploratoire calculé. Les valeurs d’origine restent conservées.');}
 });
 $('#phosphate-refresh').addEventListener('click',()=>openPhosphate(true));
 $('#phosphate-table-filter').addEventListener('change',()=>{state.page=0;renderTable();});$('#phosphate-previous').addEventListener('click',()=>{state.page--;renderTable();});$('#phosphate-next').addEventListener('click',()=>{state.page++;renderTable();});
 $('#phosphate-export-model').addEventListener('click',()=>download('model'));$('#phosphate-export-evaluation').addEventListener('click',()=>download('evaluation'));$('#phosphate-export-predictions').addEventListener('click',()=>download('predictions'));
 $('#phosphate-export-scatter').addEventListener('click',()=>saveSVG(scatterSVG(),'U_P2O5_relation.svg'));$('#phosphate-export-depth').addEventListener('click',()=>saveSVG(depthSVG(),'U_P2O5_estimation_exploratoire.svg'));
 window.addEventListener('beforeunload',event=>{if(state.configDirty||state.reviewDirty||state.preview){event.preventDefault();event.returnValue='';}});
}
