import * as THREE from 'three';
import {OrbitControls} from '/vendor/examples/jsm/controls/OrbitControls.js';

const $ = id => document.getElementById(id);
let config, sessionId, review, selectedFile, sampleSelected=false, dirty=false, busy=false;
let scene, camera, renderer, controls, object;
let repairUsed=0,repairLimit=3;
let descId=null,descRecord=null,descDraft=null,descDirty=false,descImage=null;
const status = (text, error=false) => {$('status').textContent=text; $('status').classList.toggle('error',error);};
function buttons(){
  $('analyze').disabled=busy;$('describe').disabled=busy;
  for(const el of document.querySelectorAll('#describe-content input, #describe-content select, #describe-content button'))el.disabled=busy;
  if(descRecord){$('describe-save').disabled=busy||!descDirty;$('describe-write').disabled=busy||descDirty||!$('describe-consent').checked;}
  for(const id of ['measure-open','measure-clear','repair-feedback','repair-consent','answers-consent','mouse-drawing','cad-code','mouse-loft','sample','drawing','mode','api-consent','accept','ir'])$(id).disabled=busy;
  for(const input of document.querySelectorAll('#base-fields input, #questions input, #repair-change-list input'))input.disabled=busy;
  $('save').disabled=busy || !review || !dirty;
  $('confirm').disabled=busy || !review?.ready_for_confirmation || dirty || !$('accept').checked || !changesAccepted();
  $('generate').disabled=busy || !review?.generation_allowed || dirty;
  $('answers-send').disabled=busy || !review || !Object.keys(typedAnswers()).length || !$('answers-consent').checked || repairUsed>=repairLimit;
  $('repair').disabled=busy || !review || dirty || !$('repair-consent').checked || repairUsed>=repairLimit;
}
async function request(url, options={}){
  const response=await fetch(url,{...options,headers:{...(options.headers||{}),...(options.method==='POST'?{'X-Showcase-Token':config.token}:{})}});
  const data=await response.json();
  if(!response.ok) throw new Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail));
  return data;
}
const post=(url,body)=>request(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body??{})});
async function run(message, action){
  busy=true; buttons(); status(message);
  try{await action();}catch(error){status((sessionId&&review?`Saved review ${sessionId.slice(0,8)} · revision ${review.revision}: `:'')+error.message,true);}finally{busy=false;buttons();}
}
const typedAnswers=()=>{const a={};for(const i of $('questions').querySelectorAll('input'))if(i.value.trim())a[i.dataset.question]=i.value.trim();return a;};
const changesAccepted=()=>[...$('repair-change-list').querySelectorAll('input')].every(i=>i.checked);
function markDirty(){dirty=true;$('accept').checked=false;buttons();status('Corrections pending. Save as a new revision, then review and confirm again.');}
function clearModel(){if(object){scene.remove(object);object.geometry.dispose();object.material.dispose();object=null;}$('empty-view').hidden=false;$('downloads').hidden=true;$('fidelity').hidden=true;$('dimensions').textContent='—';$('volume').textContent='—';$('validity').textContent='Not generated';$('model-state').textContent='Awaiting confirmed geometry';}
function rememberSession(){const url=new URL(location.href);if(sessionId)url.searchParams.set('session',sessionId);else url.searchParams.delete('session');history.replaceState(null,'',url);}
function clearSession(){clearDescription();sessionId=null;queueMicrotask(()=>updateMeasureBox());repairUsed=0;repairLimit=3;rememberSession();review=null;dirty=false;$('review-content').hidden=true;$('review-empty').hidden=false;$('revision').textContent='No proposal';$('step2').classList.remove('active');$('step3').classList.remove('active');clearModel();buttons();}
function showSource(url,name){$('source-image').src=url;$('source-name').textContent=name;$('source-preview').hidden=false;resetMeasure();}
$('drawing').addEventListener('change',()=>{selectedFile=$('drawing').files[0];sampleSelected=false;clearSession();if(selectedFile)showSource(URL.createObjectURL(selectedFile),selectedFile.name);});
$('sample').onclick=()=>{selectedFile=null;sampleSelected=true;$('drawing').value='';clearSession();showSource('/api/sample','Sample · dimensioned enclosure drawing');status('Sample selected. Choose Claude for actual image interpretation or a clearly labeled mock preset.');};
const AI_MODES=['claude_script'];
$('mode').onchange=()=>{const mode=$('mode').value,mock=!AI_MODES.includes(mode);$('consent-row').hidden=mock;$('mode-note').textContent=mock?'Preset data only. This mode does not read drawing pixels or make an API call.':mode==='claude_script'?'Experimental: Anthropic Claude proposes a CAD script and design assumptions. Your image is sent to Anthropic only when you analyze it; each request is billed to your Claude credit. Review and confirm before isolated generation.':'Experimental: Anthropic Claude proposes a CAD script and design assumptions. Your image is sent to Anthropic only when you analyze it; each request is billed to your Claude credit. Review and confirm before isolated generation.';$('api-consent').checked=false;updateMeasureBox();};
$('analyze').onclick=()=>run('Interpreting drawing… AI requests can take up to 4 minutes.',async()=>{
  if(!selectedFile&&!sampleSelected)throw new Error('Choose a drawing or load the sample first.');
  const mode=$('mode').value;
  if(AI_MODES.includes(mode)&&!$('api-consent').checked)throw new Error('Accept the drawing upload and API request notice before analyzing.');
  const form=new FormData();form.set('mode',mode);form.set('use_sample',sampleSelected?'true':'false');form.set('allow_api',$('api-consent').checked?'true':'false');if(selectedFile)form.set('file',selectedFile);
  if(measureRequest&&SCRIPT_MODES.includes(mode))form.set('measurements',JSON.stringify(measureRequest));
  const data=await request('/api/interpret',{method:'POST',body:form});
  clearModel();$('step3').classList.remove('active');sessionId=data.session_id;renderReview(data.review);$('api-consent').checked=false;resetMeasure();$('step2').classList.add('active');status('Interpretation ready. Review dimensions, questions and assumptions before confirming.');
});
function textList(target,entries){target.replaceChildren();for(const text of entries){const p=document.createElement('p');p.textContent=text;target.append(p);}}
function showRepairCounts(counts){
  repairUsed=counts.attempts_used;repairLimit=counts.attempt_limit;
  $('repair-count').textContent=`${repairUsed} / ${repairLimit} repair requests used`;
  $('repair-provenance').textContent=counts.human_assisted_history?'This session contains human engineering corrections. Start a fresh drawing analysis to test AI generation without those edits.':'Fresh AI session: no manual geometry corrections recorded.';
}
function renderReview(next){
  rememberSession();
  review=next;dirty=false;$('review-content').hidden=false;$('review-empty').hidden=true;$('accept').checked=false;
  const proposal=review.interpretation, ir=proposal.geometry_ir;
  if(review.revision===1){repairUsed=0;$('repair-count').textContent='0 / 3 repair requests used';}
  $('axis-label').textContent=['3','4'].includes(ir.schema_version)?'X · width   Y · length   Z · height':'X · width   Y · height   Z · depth';
  $('revision').textContent=`Revision ${review.revision} · ${review.status.replaceAll('_',' ')}`;
  $('session-link').href=`/?session=${sessionId}`;$('session-link').textContent=`Reopen saved review ${sessionId.slice(0,8)} · revision ${review.revision}`;
  $('provider-label').textContent=proposal.provider.startsWith('mock:')?'MOCK PRESET · NO IMAGE INTERPRETATION':`GEMINI VISION (REMOVED PROVIDER) · ${proposal.provider.slice(7)}`;
  if(proposal.provider.startsWith('design:'))$('provider-label').textContent='DESIGN PROPOSAL · NO AI REQUEST';
  if(proposal.provider.startsWith('gemini-script:'))$('provider-label').textContent=`GEMINI CAD SCRIPT (REMOVED PROVIDER, NO AI REPAIR) · ${proposal.provider.slice(14)}`;
  if(proposal.provider.startsWith('gemini-script-repair:'))$('provider-label').textContent=`GEMINI REPAIR PROPOSAL (REMOVED PROVIDER, NO AI REPAIR) · ${proposal.provider.slice(21)}`;
  if(proposal.provider.startsWith('claude-script:'))$('provider-label').textContent=`EXPERIMENTAL CLAUDE CAD SCRIPT · ${proposal.provider.slice(14)}`;
  if(proposal.provider.startsWith('claude-script-repair:'))$('provider-label').textContent=`CLAUDE REPAIR PROPOSAL · ${proposal.provider.slice(21)}`;
  const claudeSession=proposal.provider.startsWith('claude-script');
  if(proposal.provider.startsWith('gemini-script:')&&proposal.summary.startsWith('CORRECTED PROPOSAL:'))$('provider-label').textContent='ENGINEERING CORRECTION · ORIGINAL GEMINI PROPOSAL IN HISTORY (REMOVED PROVIDER, NO AI REPAIR)';
  $('script-review').hidden=ir.schema_version!=='4';$('cad-plan').textContent=ir.plan||'';$('cad-code').value=ir.code||'';
  $('repair-panel').hidden=ir.schema_version!=='4'||!claudeSession;$('repair-consent').checked=false;
  $('repair-provenance').textContent=proposal.summary.startsWith('CORRECTED PROPOSAL:')?'This is an engineering-corrected session. Start fresh to test drawing-only AI generation.':'';
  $('summary').textContent=proposal.summary;
  // Overall sizes the AI estimated because the drawing does not give them (its "ESTIMATE:" assumptions).
  const sizeNames={'/width_mm':'X width','/height_mm':'Y length','/depth_mm':'Z height'};
  const estimated=proposal.assumptions.filter(a=>sizeNames[a.field_pointer]&&a.text.trim().toUpperCase().startsWith('ESTIMATE')&&typeof ir[a.field_pointer.slice(1)]==='number');
  $('estimates').hidden=!estimated.length;
  $('estimates').textContent=estimated.length?'ESTIMATED BY THE AI, NOT WRITTEN ON THE DRAWING: '+estimated.map(a=>`${sizeNames[a.field_pointer]} ${ir[a.field_pointer.slice(1)]} mm`).join(', ')+'. Check these before you confirm. To change one, edit it in the dimensions below, save, then ask Claude for a repair so the script is rebuilt to your size (one paid request).':'';$('ir').value=JSON.stringify(ir,null,2);
  $('base-fields').replaceChildren();
  const baseFields=['3','4'].includes(ir.schema_version)?[['width_mm','Width X · mm'],['height_mm','Length Y · mm'],['depth_mm','Height Z · mm']]:[['width_mm','Width · mm'],['height_mm','Height · mm'],['depth_mm','Depth · mm'],['corner_radius_mm','Corner R · mm']];
  for(const [key,label] of baseFields){
    if(ir.schema_version==='3' && key==='corner_radius_mm')continue;
    const wrapper=document.createElement('label');wrapper.textContent=label;const input=document.createElement('input');input.type='number';input.step='any';input.value=ir[key]??'';input.setAttribute('aria-label',label);
    input.oninput=()=>{try{const edited=JSON.parse($('ir').value);edited[key]=input.value===''?null:Number(input.value);$('ir').value=JSON.stringify(edited,null,2);markDirty();}catch{status('Fix the advanced JSON syntax before changing these fields.',true);}};wrapper.append(input);$('base-fields').append(wrapper);
  }
  const features=ir.features||[];$('feature-count').textContent=`(${features.length})`;$('features').replaceChildren();
  if(ir.schema_version==='4'){
    $('feature-count').textContent='(defined in script · review modelling plan)';
    if(ir.shape_checks){
      textList($('features'),[...(ir.shape_checks.symmetry_x?['Required: symmetry about X=0.']:[]),
        ...(ir.shape_checks.sections||[]).map(s=>`Required section: Y ${s.y_mm} mm · width ${s.width_mm} mm · height ${s.height_mm} mm`)]);
    }
  }
  if(ir.schema_version==='3'){
    $('feature-count').textContent=`(loft · ${ir.sections.length} sections)`;
    textList($('features'),ir.sections.map(s=>`${s.section_id}: Y ${s.y_mm} mm · width ${s.width_mm} mm · height ${s.height_mm} mm`));
  }
  for(const feature of features){const card=document.createElement('div');card.className='feature-card';const heading=document.createElement('b');heading.textContent=feature.feature_id+' · '+feature.operation.replaceAll('_',' ');const dims=document.createElement('span');dims.textContent=`Center (${feature.x_mm??'?'}, ${feature.y_mm??'?'}) mm · `+(feature.operation==='rectangular_recess'?`${feature.width_mm??'?'} × ${feature.height_mm??'?'} mm`:`Ø${feature.diameter_mm??'?'} mm`)+(feature.operation==='through_hole'?' · through':` · depth ${feature.depth_mm??'?'} mm`);card.append(heading,dims);$('features').append(card);}
  textList($('evidence'),proposal.evidence.map(e=>e.description));const changed=a=>a.item_id.startsWith('repair_change_');
  textList($('assumptions'),proposal.assumptions.filter(a=>!changed(a)).map(a=>a.text));
  $('repair-change-list').replaceChildren(...proposal.assumptions.filter(changed).map(a=>{const box=el('input',{type:'checkbox'});box.onchange=buttons;return el('label',{className:'check'},box,el('span',{textContent:a.text}));}));
  $('repair-changes').hidden=!proposal.assumptions.some(changed);
  $('questions').replaceChildren();$('questions-title').hidden=!proposal.questions.length;
  for(const question of proposal.questions){const label=document.createElement('label');label.textContent=question.text;const input=document.createElement('input');input.dataset.question=question.item_id;input.value=review.answers[question.item_id]||'';input.placeholder='Your answer';input.oninput=markDirty;label.append(input);$('questions').append(label);}
  $('answers-panel').hidden=!proposal.questions.length||ir.schema_version!=='4'||!claudeSession;$('answers-consent').checked=false;
  textList($('blockers'),review.blockers);buttons();
}
$('ir').oninput=markDirty;$('accept').onchange=buttons;
$('repair-consent').onchange=buttons;$('answers-consent').onchange=buttons;
$('repair').onclick=()=>run('Asking Claude to compare the drawing, prior script and available CAD evidence…',async()=>{
  if(dirty||!$('repair-consent').checked)throw new Error('Save edits and consent to one repair request first.');
  const feedback=$('repair-feedback').value.trim();if(!feedback)throw new Error('Describe what needs correcting.');
  $('repair-consent').checked=false;
  await sendRepair(feedback);
});
// Answers alone never change the script: save them, then ask Claude to apply them (one paid request).
$('answers-send').onclick=()=>run('Saving your answers and asking Claude to apply them…',async()=>{
  const answers=typedAnswers();
  if(!$('answers-consent').checked||!Object.keys(answers).length)throw new Error('Answer a question and allow one Claude request first.');
  $('answers-consent').checked=false;
  renderReview(await post(`/api/sessions/${sessionId}/revise`,{geometry_ir:JSON.parse($('ir').value),answers}));
  await sendRepair('Apply my answers to your questions to the model. Keep everything else as it is.');
});
async function sendRepair(feedback){
  try{
    const data=await post(`/api/sessions/${sessionId}/repair`,{revision:review.revision,digest:review.digest,feedback,allow_api:true});
    clearModel();renderReview(data.review);
    status('Claude proposed a new revision. Review the changes and assumptions, confirm, then Generate CAD. Nothing was executed or approved by the repair request.');
  }finally{
    try{
      showRepairCounts(await request(`/api/sessions/${sessionId}/repair-status`));
    }catch{$('repair-count').textContent='Request count unavailable. Refresh before another repair.';repairUsed=repairLimit;}
  }
}
$('cad-code').oninput=()=>{try{const edited=JSON.parse($('ir').value);edited.code=$('cad-code').value;$('ir').value=JSON.stringify(edited,null,2);markDirty();}catch{status('Fix Advanced Geometry IR JSON before editing the script.',true);}};
$('mouse-drawing').onclick=()=>run('Loading mouse concept drawing…',async()=>{
  const response=await fetch('/api/mouse-concept');if(!response.ok)throw new Error('Mouse drawing could not be loaded.');
  selectedFile=new File([await response.blob()],'computer_mouse_concept.png',{type:'image/png'});
  sampleSelected=false;$('drawing').value='';clearSession();showSource('/api/mouse-concept',selectedFile.name);
  $('mode').value='claude_script';$('mode').onchange();
  status('Mouse drawing selected. Allow one Claude request, then Analyze. Review the returned plan, script and assumptions before confirming.');
});
$('mouse-loft').onclick=()=>run('Preparing mouse cross-sections for review…',async()=>{
  const data=await post('/api/mouse-loft-proposal');
  clearSession();selectedFile=null;sampleSelected=false;$('drawing').value='';
  showSource('/api/mouse-concept','Mouse concept · proposed sections, no pixel analysis');
  sessionId=data.session_id;renderReview(data.review);$('step2').classList.add('active');
  status('Review the eight proposed sections and solid-body assumptions. Edit sections in Advanced Geometry IR, save, then confirm before generating.');
});
$('save').onclick=()=>run('Validating corrections…',async()=>{const ir=JSON.parse($('ir').value),answers=typedAnswers();const next=await post(`/api/sessions/${sessionId}/revise`,{geometry_ir:ir,answers});renderReview(next);status(next.blockers.length?'Revision saved with blockers. Resolve them before confirmation.':'Saved. Answers alone do not change the model; send them to Claude to apply them. Otherwise review and confirm this revision.');});
$('confirm').onclick=()=>run('Recording confirmation for this exact revision…',async()=>{
  if(dirty||!$('accept').checked)throw new Error('Save corrections and accept the current revision first.');
  const next=await post(`/api/sessions/${sessionId}/confirm`,{revision:review.revision,digest:review.digest,accepted_assumptions:review.interpretation.assumptions.map(a=>a.item_id),confirmed:true});renderReview(next);status('Interpretation confirmed. Generate CAD to build and validate the actual solid.');
});
// Outline match against the views boxed in the measuring step (computed by the server, no AI).
function showFidelity(f,prefix){
  const views=Object.entries(f?.views||{}),scored=views.filter(([,v])=>!v.error);
  $('download-fidelity').hidden=!scored.length;if(scored.length)$('download-fidelity').href=prefix+'/drawing_fidelity.png';
  $('fidelity').hidden=!f;if(!f)return;
  $('fidelity').textContent=(f.error||!views.length)?`Match to drawing: could not be scored (${f.error||'no views'}).`:
    'Match to drawing, outer outline only (1.000 = same outline): '+views.map(([name,v])=>v.error?`${name}: not scored`:
      `${name}: ${v.iou.toFixed(3)}, edges off by up to ${v.p95_dev_mm} mm (95%), ${v.max_dev_mm} mm worst`).join(' · ')+'. Holes and inner lines are not checked.';
}
async function showModel(data,revision){
  const prefix=`/api/sessions/${sessionId}/exports/${data.run}`;
  const mesh=await request(prefix+'/mesh');showMesh(mesh.positions);
  $('dimensions').textContent=data.report.cad.dimensions_mm.map(n=>Number(n.toFixed(3))).join(' × ')+' mm';$('validity').textContent='Valid solid · shape needs review';$('volume').textContent=data.report.cad.volume_mm3.toLocaleString(undefined,{maximumFractionDigits:2})+' mm³';$('model-state').textContent=revision===review.revision?`Generated revision ${revision}`:`Older model · revision ${revision}`;
  for(const [id,name] of [['download-step','blank.step'],['download-stl','blank.stl'],['download-report','validation.json']])$(id).href=prefix+'/'+name;
  $('download-views').href=prefix+'/model_views.png';$('download-views').hidden=!data.report.model_views;
  showFidelity(data.drawing_fidelity,prefix);
  $('downloads').hidden=false;$('step3').classList.add('active');
}
$('generate').onclick=()=>run('Building solid, validating features, checking STEP round-trip and STL…',async()=>{
  await showModel(await post(`/api/sessions/${sessionId}/generate`),review.revision);
  status('CAD geometry/export checks passed. Compare the actual model with the drawing; these checks do not establish visual resemblance.');
});
// ---- Measuring tool: one known size + a box per view, measured locally by /api/measure (no AI). ----
const VIEW_NAMES={front:'Front',right_side:'Right side',left_side:'Left side',top:'Top'};
const VIEW_COLORS={front:'#7b5cff',right_side:'#0a9e6e',left_side:'#d17a00',top:'#d6336c'};
let measureRequest=null,measureResult=null;           // accepted measurements sent with Analyze
let mImage=null,mScale=1,mTool='known',mKnown=[],mBoxes={},mDrag=null,mResult=null;
const SCRIPT_MODES=['claude_script'];
function measureSource(form){if(selectedFile)form.set('file',selectedFile);form.set('use_sample',sampleSelected?'true':'false');}
function updateMeasureBox(){
  const show=SCRIPT_MODES.includes($('mode').value)&&(selectedFile||sampleSelected)&&!sessionId;
  $('measure-box').hidden=!show;
  $('measure-summary').hidden=!measureRequest;$('measure-clear').hidden=!measureRequest;
  $('measure-open').textContent=measureRequest?'Edit measurements':'Open measuring tool';
  if(measureResult)$('measure-summary').textContent=`Using: ${measureRequest.known_mm} mm known size · `+Object.entries(measureResult.views).map(([v,m])=>`${VIEW_NAMES[v]} ${m.width_mm} × ${m.height_mm} mm`).join(' · ');
}
function resetMeasure(){measureRequest=null;measureResult=null;mKnown=[];mBoxes={};mResult=null;$('known-mm').value='';$('known-label').value='';updateMeasureBox();}
function mHelp(){
  const text={known:'Click the two ends of ONE size you know, ideally the longest (click the ends of its dimension or extension lines). Type its value above. Hold Alt for a slanted line; otherwise nearly level/upright lines snap straight.',
    view:`Drag a box around the ${VIEW_NAMES[mTool]?.toLowerCase()} view only. Dimension lines and text should cross the box edge, not sit fully inside it. Drag again to replace it.`};
  $('measure-help').textContent=mTool==='known'?text.known:text.view;
  for(const b of document.querySelectorAll('.tool')){b.classList.toggle('active',b.dataset.tool===mTool);b.classList.toggle('done',b.dataset.tool==='known'?mKnown.length===2:!!mBoxes[b.dataset.tool]);}
}
function mDraw(){
  const c=$('measure-canvas'),g=c.getContext('2d');g.clearRect(0,0,c.width,c.height);g.drawImage(mImage,0,0,c.width,c.height);
  g.lineWidth=2;g.font='600 14px Segoe UI, Arial';
  for(const [view,b] of Object.entries(mBoxes)){g.strokeStyle=g.fillStyle=VIEW_COLORS[view];g.setLineDash([6,4]);g.strokeRect(b[0]*mScale,b[1]*mScale,(b[2]-b[0])*mScale,(b[3]-b[1])*mScale);g.setLineDash([]);g.fillText(VIEW_NAMES[view],b[0]*mScale+4,b[1]*mScale-6);}
  if(mDrag){const [x0,y0,x1,y1]=mDrag.box;g.strokeStyle=VIEW_COLORS[mTool];g.strokeRect(x0*mScale,y0*mScale,(x1-x0)*mScale,(y1-y0)*mScale);}
  if(mKnown.length){g.strokeStyle=g.fillStyle='#e8590c';const [a,b]=[mKnown[0],mKnown[1]||mKnown[0]];g.beginPath();g.moveTo(a[0]*mScale,a[1]*mScale);g.lineTo(b[0]*mScale,b[1]*mScale);g.stroke();
    for(const p of mKnown){g.beginPath();g.arc(p[0]*mScale,p[1]*mScale,4,0,7);g.fill();}
    if(mKnown.length===2){const v=$('known-mm').value;g.fillText(`${v||'?'} mm`,(a[0]+b[0])/2*mScale+6,(a[1]+b[1])/2*mScale-6);}}
}
function mPoint(event){const r=$('measure-canvas').getBoundingClientRect(),c=$('measure-canvas');
  const x=(event.clientX-r.left)*(c.width/r.width)/mScale,y=(event.clientY-r.top)*(c.height/r.height)/mScale;
  return [Math.max(0,Math.min(mImage.naturalWidth,Math.round(x*10)/10)),Math.max(0,Math.min(mImage.naturalHeight,Math.round(y*10)/10))];}
function mLoupe(p){const l=$('loupe'),g=l.getContext('2d'),half=25;g.imageSmoothingEnabled=false;g.fillStyle='#fff';g.fillRect(0,0,200,200);
  g.drawImage(mImage,p[0]-half,p[1]-half,half*2,half*2,0,0,200,200);g.strokeStyle='#e8590c';g.lineWidth=1;g.beginPath();g.moveTo(100,0);g.lineTo(100,200);g.moveTo(0,100);g.lineTo(200,100);g.stroke();}
function mFit(){const stage=$('measure-stage'),c=$('measure-canvas');
  mScale=Math.min(stage.clientWidth/mImage.naturalWidth,stage.clientHeight/mImage.naturalHeight,1.5);
  c.width=Math.round(mImage.naturalWidth*mScale);c.height=Math.round(mImage.naturalHeight*mScale);mDraw();}
function mInvalidate(){mResult=null;$('measure-use').disabled=true;$('measure-result').replaceChildren();}
$('measure-canvas').addEventListener('mousedown',event=>{
  if(!mImage||event.button!==0)return;let p=mPoint(event);
  if(mTool==='known'){
    if(mKnown.length===2)mKnown=[];
    if(mKnown.length===1&&!event.altKey){const a=mKnown[0],dx=Math.abs(p[0]-a[0]),dy=Math.abs(p[1]-a[1]);if(dy<=dx*0.06)p=[p[0],a[1]];else if(dx<=dy*0.06)p=[a[0],p[1]];}
    mKnown.push(p);mInvalidate();mHelp();mDraw();
  }else{mDrag={start:p,box:[p[0],p[1],p[0],p[1]]};}
});
$('measure-canvas').addEventListener('mousemove',event=>{if(!mImage)return;const p=mPoint(event);mLoupe(p);
  if(mDrag){const s=mDrag.start;mDrag.box=[Math.min(s[0],p[0]),Math.min(s[1],p[1]),Math.max(s[0],p[0]),Math.max(s[1],p[1])];mDraw();}});
window.addEventListener('mouseup',()=>{if(!mDrag)return;const b=mDrag.box;mDrag=null;
  if(b[2]-b[0]>=20&&b[3]-b[1]>=20){mBoxes[mTool]=b;mInvalidate();}else status('That box is too small; drag around the whole view.',true);mHelp();mDraw();});
for(const b of document.querySelectorAll('.tool'))b.onclick=()=>{mTool=b.dataset.tool;mHelp();};
$('known-mm').oninput=()=>{mInvalidate();if(mImage)mDraw();};$('known-label').oninput=mInvalidate;
function mRequest(){
  const known=Number($('known-mm').value);
  if(mKnown.length!==2)throw new Error('Click both ends of the known size first.');
  if(!(known>0))throw new Error('Type the known size in mm.');
  const views=Object.entries(mBoxes).map(([view,box])=>({view,box}));
  if(!views.length)throw new Error('Box at least one view (Front, Side or Top).');
  return {known_p1:mKnown[0],known_p2:mKnown[1],known_mm:known,known_label:$('known-label').value.trim(),views};
}
function mShowResult(result){
  const box=$('measure-result');box.replaceChildren();const table=document.createElement('table');
  const head=table.insertRow();for(const t of ['View','Wide','Tall'])head.insertCell().textContent=t;
  for(const [view,m] of Object.entries(result.views)){const row=table.insertRow();row.insertCell().textContent=VIEW_NAMES[view];row.insertCell().textContent=`${m.width_mm} mm`;row.insertCell().textContent=`${m.height_mm} mm`;}
  const note=document.createElement('p');note.className='muted';
  note.textContent=`Scale: ${result.known_mm} mm over ${Math.round(result.known_length_px)} px. Values are scaled from the sketch, not exact. Check they look right before using them.`;
  box.append(table,note);
  if(result.known_length_px<300){const warn=document.createElement('p');warn.className='warn';warn.textContent='Short known size: a few pixels of clicking error changes every value. Use a longer dimension if the drawing has one.';box.append(warn);}
}
$('measure-run').onclick=async()=>{
  try{const req=mRequest();$('measure-run').disabled=true;$('measure-help').textContent='Measuring on this computer…';
    const form=new FormData();measureSource(form);form.set('request',JSON.stringify(req));
    mResult={request:req,result:await request('/api/measure',{method:'POST',body:form})};mShowResult(mResult.result);$('measure-use').disabled=false;mHelp();
  }catch(error){$('measure-help').textContent=error.message;}finally{$('measure-run').disabled=false;}
};
function mClose(){$('measure-dialog').hidden=true;document.body.style.overflow='';$('measure-open').focus();}
$('measure-use').onclick=()=>{if(!mResult)return;measureRequest=mResult.request;measureResult=mResult.result;mClose();updateMeasureBox();status('Measurements attached. They are sent with the drawing when you Analyze, as “scaled from sketch” evidence.');};
$('measure-close').onclick=mClose;
$('measure-dialog').addEventListener('keydown',event=>{if(event.key==='Escape')mClose();});
$('measure-clear').onclick=()=>{resetMeasure();status('Measurements removed. Analyze will send the drawing only.');};
$('measure-open').onclick=()=>{
  if(!selectedFile&&!sampleSelected)return status('Choose a drawing first.',true);
  const img=new Image();img.onload=()=>{mImage=img;$('measure-dialog').hidden=false;document.body.style.overflow='hidden';
    if(measureRequest){mKnown=[measureRequest.known_p1,measureRequest.known_p2];mBoxes=Object.fromEntries(measureRequest.views.map(v=>[v.view,v.box]));$('known-mm').value=measureRequest.known_mm;$('known-label').value=measureRequest.known_label;mResult={request:measureRequest,result:measureResult};mShowResult(measureResult);$('measure-use').disabled=false;}
    else mInvalidate();
    mTool=mKnown.length===2?'front':'known';requestAnimationFrame(()=>{mFit();mHelp();$('measure-close').focus();});};
  img.onerror=()=>status('The drawing could not be opened for measuring.',true);
  img.src=selectedFile?URL.createObjectURL(selectedFile):'/api/sample';
};
window.addEventListener('resize',()=>{if(mImage&&!$('measure-dialog').hidden)mFit();});

// ---- Describe first: Claude lists what the part is (no CAD); the user corrects it; then CAD is written. ----
const SOURCES={dimensioned:'written on drawing',scaled:'scaled from measuring',estimated:'AI estimate',unknown:'unknown'};
const ROLES={main_body:'Main body',added:'Added (boss, rib, stem…)',cut:'Cut (hole, pocket, cavity…)',edge_treatment:'Fillet / chamfer'};
const METHODS=['extrude','revolve','loft','sweep','box','cylinder','sphere','shell','hole','pocket','slot','fillet','chamfer','other'];
const PALETTE=['#7b5cff','#0a9e6e','#d17a00','#d6336c','#1c7ed6','#5c940d','#ae3ec9','#e8590c'];
function clearDescription(){descId=null;descRecord=null;descDraft=null;descDirty=false;descImage=null;$('describe-content').hidden=true;
  const url=new URL(location.href);url.searchParams.delete('description');history.replaceState(null,'',url);}
function descChanged(){descDirty=true;$('describe-consent').checked=false;descDraw();buttons();status('Description changes pending. Save them, then write the CAD.');}
function el(tag,props={},...children){const e=document.createElement(tag);Object.assign(e,props);e.append(...children);return e;}
function select(options,value,onchange){const s=el('select');for(const [v,t] of options)s.append(el('option',{value:v,textContent:t}));s.value=value;s.onchange=()=>onchange(s.value);return s;}
function numberInput(value,onchange){const i=el('input',{type:'number',step:'any',min:'0',value:value??''});i.oninput=()=>onchange(i.value===''?null:Number(i.value));return i;}
function textInput(value,onchange,placeholder=''){const i=el('input',{value:value??'',placeholder});i.oninput=()=>onchange(i.value);return i;}
function sizeRow(size){
  return el('div',{className:'row'},textInput(size.name,v=>{size.name=v;descChanged();},'size name'),
    numberInput(size.value_mm,v=>{size.value_mm=v;if(v!==null&&size.source==='unknown')size.source='estimated';descChanged();}),
    select(Object.entries(SOURCES),size.source,v=>{size.source=v;descChanged();}));
}
function renderDescription(record){
  descRecord=record;descDraft=structuredClone(record.description);descDirty=false;$('describe-consent').checked=false;
  $('describe-content').hidden=false;$('review-empty').hidden=true;$('step2').classList.add('active');
  $('revision').textContent=`Description revision ${record.revision} · ${record.author==='user'?'your edits':'from '+record.author}`;
  const url=new URL(location.href);url.searchParams.set('description',descId);history.replaceState(null,'',url);
  const d=descDraft;$('describe-summary').textContent=d.summary;
  $('describe-overall').replaceChildren();
  for(const [key,label] of [['width_mm','Width X'],['height_mm','Length Y'],['depth_mm','Height Z']]){
    const size=d.overall[key];
    const wrap=el('label',{textContent:label+' · mm'},numberInput(size.value_mm,v=>{size.value_mm=v;if(v!==null&&size.source==='unknown')size.source='estimated';descChanged();}),
      select(Object.entries(SOURCES),size.source,v=>{size.source=v;descChanged();}));
    $('describe-overall').append(wrap);
  }
  $('describe-hollow').value=d.hollow;$('describe-wall').value=d.wall_mm??'';
  $('describe-hollow').onchange=()=>{d.hollow=$('describe-hollow').value;descChanged();};
  $('describe-wall').oninput=()=>{d.wall_mm=$('describe-wall').value===''?null:Number($('describe-wall').value);descChanged();};
  renderComponents();
  $('describe-questions').replaceChildren();$('describe-questions-title').hidden=!d.questions.length;
  for(const q of d.questions)$('describe-questions').append(el('label',{className:'feature-card',textContent:q.text},textInput(q.answer,v=>{q.answer=v;descChanged();},'Your answer')));
  const img=new Image();img.onload=()=>{descImage=img;descDraw();};img.src=`/api/describe/${descId}/drawing`;
  buttons();
}
function renderComponents(){
  const d=descDraft;$('describe-components').replaceChildren();$('describe-count').textContent=`(${d.components.length})`;
  d.components.forEach((c,i)=>{
    const card=el('div',{className:'feature-card'});
    const head=el('b',{},el('span',{className:'swatch',style:`background:${PALETTE[i%PALETTE.length]}`}),`${c.component_id} · confidence ${c.confidence}`);
    const others=[['','(none: sits on nothing)'],...d.components.filter(o=>o!==c).map(o=>[o.component_id,o.name])];
    card.append(head,
      textInput(c.name,v=>{c.name=v;descChanged();},'name'),
      select(Object.entries(ROLES),c.role,v=>{c.role=v;descChanged();}),
      select(METHODS.map(m=>[m,'made by: '+m]),c.method,v=>{c.method=v;descChanged();}),
      el('span',{className:'size-source',textContent:'Sits on / cut from'}),select(others,c.parent??'',v=>{c.parent=v||null;descChanged();}),
      el('span',{className:'size-source',textContent:'Sizes (name · mm · where the number came from)'}),...c.sizes.map(sizeRow),
      textInput(c.relations,v=>{c.relations=v;descChanged();},'position, e.g. centred on X, 15 mm from left end'),
      textInput(c.notes,v=>{c.notes=v;descChanged();},'notes'));
    const add=el('button',{className:'secondary',textContent:'Add size'});add.onclick=()=>{if(c.sizes.length>=8)return;c.sizes.push({name:'',value_mm:null,source:'estimated'});renderComponents();descChanged();};
    const remove=el('button',{className:'secondary',textContent:'Remove component'});
    remove.onclick=()=>{d.components.splice(i,1);for(const o of d.components)if(o.parent===c.component_id)o.parent=null;renderComponents();descChanged();};
    card.append(add,remove);$('describe-components').append(card);
  });
}
function descDraw(){
  const c=$('describe-canvas');if(!descImage||!descDraft)return;
  const w=Math.min(descImage.naturalWidth,1200),h=Math.round(descImage.naturalHeight*w/descImage.naturalWidth);c.width=w;c.height=h;
  const g=c.getContext('2d');g.drawImage(descImage,0,0,w,h);g.lineWidth=2;g.font='600 14px Segoe UI, Arial';
  const label=(text,x,y,color)=>{const m=g.measureText(text).width;g.fillStyle='#ffffffdd';g.fillRect(x,y-15,m+8,19);g.fillStyle=color;g.fillText(text,x+4,y);};
  for(const v of descDraft.views){const [x0,y0,x1,y1]=v.box;g.strokeStyle='#868e96';g.setLineDash([6,4]);g.strokeRect(x0*w,y0*h,(x1-x0)*w,(y1-y0)*h);g.setLineDash([]);label(v.kind.replace('_',' '),x0*w+2,y0*h+16,'#495057');}
  descDraft.components.forEach((comp,i)=>{const color=PALETTE[i%PALETTE.length];
    for(const s of comp.seen_in){const [x0,y0,x1,y1]=s.box;g.strokeStyle=color;g.strokeRect(x0*w,y0*h,(x1-x0)*w,(y1-y0)*h);label(comp.name||comp.component_id,x0*w,y1*h+16>h?y0*h-4:y1*h+16,color);}});
}
$('describe-add').onclick=()=>{if(descDraft.components.length>=24)return;let n=descDraft.components.length+1;while(descDraft.components.some(c=>c.component_id==='user'+n))n++;
  descDraft.components.push({component_id:'user'+n,name:'',role:'added',method:'other',parent:descDraft.components.find(c=>c.role==='main_body')?.component_id??null,sizes:[],relations:'',seen_in:[],confidence:'high',notes:'Added by user'});renderComponents();descChanged();};
$('describe-consent').onchange=buttons;
$('describe').onclick=()=>run('Asking Claude to describe the part (no CAD yet)… this can take a few minutes.',async()=>{
  if(!selectedFile&&!sampleSelected)throw new Error('Choose a drawing first.');
  if(!$('api-consent').checked)throw new Error('Accept the drawing upload and API request notice first.');
  const form=new FormData();form.set('use_sample',sampleSelected?'true':'false');form.set('allow_api','true');if(selectedFile)form.set('file',selectedFile);
  if(measureRequest)form.set('measurements',JSON.stringify(measureRequest));
  const data=await request('/api/describe',{method:'POST',body:form});
  clearSession();descId=data.description_id;renderDescription(data);$('api-consent').checked=false;
  status('Description ready. Check every component, size and question on the drawing, correct what is wrong, save, then write the CAD.');
});
$('describe-save').onclick=()=>run('Saving description changes…',async()=>{
  const data=await post(`/api/describe/${descId}/revise`,{revision:descRecord.revision,digest:descRecord.digest,description:descDraft});
  renderDescription(data);status('Description saved. Allow one request and write the CAD when it is right.');
});
$('describe-write').onclick=()=>run('Asking Claude to write CAD from your confirmed description… AI requests can take up to 4 minutes.',async()=>{
  if(descDirty||!$('describe-consent').checked)throw new Error('Save your changes and allow the request first.');
  const form=new FormData();form.set('mode','claude_script');form.set('allow_api','true');form.set('description_id',descId);
  form.set('description_revision',String(descRecord.revision));form.set('description_digest',descRecord.digest);
  const data=await request('/api/interpret',{method:'POST',body:form});
  const drawingUrl=`/api/describe/${descId}/drawing`;clearSession();showSource(drawingUrl,'Described drawing');
  sessionId=data.session_id;renderReview(data.review);$('step2').classList.add('active');
  status('CAD proposal ready, built from your description. Review the plan and assumptions before confirming.');
});
function initViewer(){
  const container=$('viewport');scene=new THREE.Scene();camera=new THREE.PerspectiveCamera(35,1,.01,10000);camera.up.set(0,0,1);camera.position.set(145,-165,140);
  try{renderer=new THREE.WebGLRenderer({antialias:true,alpha:true});}catch{status('WebGL is unavailable in this browser. CAD exports still work; try a browser with hardware acceleration.',true);return;}
  renderer.setPixelRatio(Math.min(devicePixelRatio,2));container.prepend(renderer.domElement);controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=true;controls.target.set(0,0,12);
  scene.add(new THREE.HemisphereLight(0xe2e9ff,0x484050,2.2));const light=new THREE.DirectionalLight(0xffffff,3);light.position.set(60,-80,150);scene.add(light);const fill=new THREE.DirectionalLight(0xa18aff,1.3);fill.position.set(-80,30,60);scene.add(fill);
  const grid=new THREE.GridHelper(250,25,0x4b5064,0x333b4e);grid.rotation.x=Math.PI/2;grid.position.z=-.2;scene.add(grid);
  new ResizeObserver(()=>{const w=container.clientWidth,h=container.clientHeight;camera.aspect=w/h;camera.updateProjectionMatrix();renderer.setSize(w,h);}).observe(container);
  renderer.setAnimationLoop(()=>{controls.update();renderer.render(scene,camera);});
}
function fit(){if(!object||!renderer)return;const b=new THREE.Box3().setFromObject(object),center=b.getCenter(new THREE.Vector3()),size=b.getSize(new THREE.Vector3()),distance=Math.max(size.x,size.y,size.z)*2.2;controls.target.copy(center);camera.position.copy(center).add(new THREE.Vector3(distance,-distance*1.2,distance));camera.updateProjectionMatrix();controls.update();}
function showMesh(positions){if(!renderer)return;clearModel();const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));geometry.computeVertexNormals();object=new THREE.Mesh(geometry,new THREE.MeshStandardMaterial({color:0xb7a5fa,roughness:.38,metalness:.12}));scene.add(object);$('empty-view').hidden=true;fit();}
$('fit').onclick=fit;$('wire').onclick=()=>{if(object)object.material.wireframe=!object.material.wireframe;};
initViewer();
try{
  config=await request('/api/config');$('connection').textContent=config.claude_configured?`Claude · ${config.claude_model}`:'Claude key needed';
  const saved=new URL(location.href).searchParams.get('session'),savedDescription=new URL(location.href).searchParams.get('description');
  if(!saved&&savedDescription){
    if(!/^[a-f0-9]{32}$/.test(savedDescription))throw new Error('Invalid saved description link.');
    descId=savedDescription;renderDescription(await request(`/api/describe/${savedDescription}`));
    showSource(`/api/describe/${savedDescription}/drawing`,'Described drawing');descId=savedDescription;
    status('Saved part description restored. Check it, save changes, then write the CAD.');
  }
  if(saved){
    if(!/^[a-f0-9]{32}$/.test(saved))throw new Error('Invalid saved session link.');
    const restored=await request(`/api/sessions/${saved}`);
    sessionId=saved;renderReview(restored);$('step2').classList.add('active');
    showSource(`/api/sessions/${saved}/drawing`,'Saved session drawing');
    const provider=restored.interpretation.provider;
    $('mode').value=provider.startsWith('mock:missing_depth')?'missing_depth':provider.startsWith('mock:')?'mock':'claude_script';$('mode').onchange();
    showRepairCounts(await request(`/api/sessions/${saved}/repair-status`));
    status('Saved review restored. Review the latest revision and assumptions; generation requires its exact confirmation.');
    const model=await request(`/api/sessions/${saved}/latest-model`);
    if(model.run){await showModel(model,model.revision);if(model.revision!==restored.revision)status(`Saved review restored. The model shown was built from revision ${model.revision}, not from the latest revision ${restored.revision}.`);}
  }
}catch(error){status(error.message,true);}
buttons();
