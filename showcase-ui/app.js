import * as THREE from 'three';
import {OrbitControls} from '/vendor/examples/jsm/controls/OrbitControls.js';

const $ = id => document.getElementById(id);
let config, sessionId, review, selectedFile, sampleSelected=false, dirty=false, busy=false;
let scene, camera, renderer, controls, object;
let repairUsed=0,repairLimit=3;
const status = (text, error=false) => {$('status').textContent=text; $('status').classList.toggle('error',error);};
function buttons(){
  $('analyze').disabled=busy;
  for(const id of ['repair-feedback','repair-consent','mouse-drawing','cad-code','mouse-loft','sample','drawing','mode','api-consent','accept','ir'])$(id).disabled=busy;
  for(const input of document.querySelectorAll('#base-fields input, #questions input'))input.disabled=busy;
  $('save').disabled=busy || !review || !dirty;
  $('confirm').disabled=busy || !review?.ready_for_confirmation || dirty || !$('accept').checked;
  $('generate').disabled=busy || !review?.generation_allowed || dirty;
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
function markDirty(){dirty=true;$('accept').checked=false;buttons();status('Corrections pending. Save as a new revision, then review and confirm again.');}
function clearModel(){if(object){scene.remove(object);object.geometry.dispose();object.material.dispose();object=null;}$('empty-view').hidden=false;$('downloads').hidden=true;$('dimensions').textContent='—';$('volume').textContent='—';$('validity').textContent='Not generated';$('model-state').textContent='Awaiting confirmed geometry';}
function rememberSession(){const url=new URL(location.href);if(sessionId)url.searchParams.set('session',sessionId);else url.searchParams.delete('session');history.replaceState(null,'',url);}
function clearSession(){sessionId=null;repairUsed=0;repairLimit=3;rememberSession();review=null;dirty=false;$('review-content').hidden=true;$('review-empty').hidden=false;$('revision').textContent='No proposal';$('step2').classList.remove('active');$('step3').classList.remove('active');clearModel();buttons();}
function showSource(url,name){$('source-image').src=url;$('source-name').textContent=name;$('source-preview').hidden=false;}
$('drawing').addEventListener('change',()=>{selectedFile=$('drawing').files[0];sampleSelected=false;clearSession();if(selectedFile)showSource(URL.createObjectURL(selectedFile),selectedFile.name);});
$('sample').onclick=()=>{selectedFile=null;sampleSelected=true;$('drawing').value='';clearSession();showSource('/api/sample','Sample · dimensioned enclosure drawing');status('Sample selected. Choose Gemini for actual image interpretation or a clearly labeled mock preset.');};
const AI_MODES=['gemini','gemini_script','claude_script'];
$('mode').onchange=()=>{const mode=$('mode').value,mock=!AI_MODES.includes(mode);$('consent-row').hidden=mock;$('consent-vendor').textContent=mode==='claude_script'?'Anthropic (Claude)':'Google';$('mode-note').textContent=mock?'Preset data only. This mode does not read drawing pixels or make an API call.':mode==='claude_script'?'Experimental: Anthropic Claude proposes a CAD script and design assumptions. Your image is sent to Anthropic only when you analyze it; each request is billed to your Claude credit. Review and confirm before isolated generation.':mode==='gemini_script'?'Experimental: Google proposes a CAD script and design assumptions. Review and confirm before isolated generation.':'Your image is sent to Google only when you analyze it.';$('api-consent').checked=false;};
$('analyze').onclick=()=>run('Interpreting drawing… AI requests can take up to 4 minutes.',async()=>{
  if(!selectedFile&&!sampleSelected)throw new Error('Choose a drawing or load the sample first.');
  const mode=$('mode').value;
  if(AI_MODES.includes(mode)&&!$('api-consent').checked)throw new Error('Accept the drawing upload and API request notice before analyzing.');
  const form=new FormData();form.set('mode',mode);form.set('use_sample',sampleSelected?'true':'false');form.set('allow_api',$('api-consent').checked?'true':'false');if(selectedFile)form.set('file',selectedFile);
  const data=await request('/api/interpret',{method:'POST',body:form});
  clearModel();$('step3').classList.remove('active');sessionId=data.session_id;renderReview(data.review);$('api-consent').checked=false;$('step2').classList.add('active');status('Interpretation ready. Review dimensions, questions and assumptions before confirming.');
});
function textList(target,entries){target.replaceChildren();for(const text of entries){const p=document.createElement('p');p.textContent=text;target.append(p);}}
function showRepairCounts(counts){
  repairUsed=counts.attempts_used;repairLimit=counts.attempt_limit;
  $('repair-count').textContent=`${repairUsed} / ${repairLimit} repair requests used`;
  $('repair-provenance').textContent=counts.human_assisted_history?'This session contains human engineering corrections. Start a fresh drawing analysis to test Gemini generation without those edits.':'Fresh AI session: no manual geometry corrections recorded.';
}
function renderReview(next){
  rememberSession();
  review=next;dirty=false;$('review-content').hidden=false;$('review-empty').hidden=true;$('accept').checked=false;
  const proposal=review.interpretation, ir=proposal.geometry_ir;
  if(review.revision===1){repairUsed=0;$('repair-count').textContent='0 / 3 repair requests used';}
  $('axis-label').textContent=['3','4'].includes(ir.schema_version)?'X · width   Y · length   Z · height':'X · width   Y · height   Z · depth';
  $('revision').textContent=`Revision ${review.revision} · ${review.status.replaceAll('_',' ')}`;
  $('session-link').href=`/?session=${sessionId}`;$('session-link').textContent=`Reopen saved review ${sessionId.slice(0,8)} · revision ${review.revision}`;
  $('provider-label').textContent=proposal.provider.startsWith('mock:')?'MOCK PRESET · NO IMAGE INTERPRETATION':`GEMINI VISION · ${proposal.provider.slice(7)}`;
  if(proposal.provider.startsWith('design:'))$('provider-label').textContent='DESIGN PROPOSAL · NO AI REQUEST';
  if(proposal.provider.startsWith('gemini-script:'))$('provider-label').textContent=`EXPERIMENTAL GEMINI CAD SCRIPT · ${proposal.provider.slice(14)}`;
  if(proposal.provider.startsWith('gemini-script-repair:'))$('provider-label').textContent=`GEMINI REPAIR PROPOSAL · ${proposal.provider.slice(21)}`;
  if(proposal.provider.startsWith('claude-script:'))$('provider-label').textContent=`EXPERIMENTAL CLAUDE CAD SCRIPT · ${proposal.provider.slice(14)}`;
  if(proposal.provider.startsWith('claude-script-repair:'))$('provider-label').textContent=`CLAUDE REPAIR PROPOSAL · ${proposal.provider.slice(21)}`;
  const claudeSession=proposal.provider.startsWith('claude-script');
  $('repair-vendor').textContent=claudeSession?'Anthropic (Claude)':'Google (Gemini)';$('repair-consent-vendor').textContent=claudeSession?'Claude':'Gemini';
  $('repair-title').textContent=claudeSession?'Ask Claude to repair':'Ask Gemini to repair';$('repair').textContent=$('repair-title').textContent;
  if(proposal.provider.startsWith('gemini-script:')&&proposal.summary.startsWith('CORRECTED PROPOSAL:'))$('provider-label').textContent='ENGINEERING CORRECTION · ORIGINAL GEMINI PROPOSAL IN HISTORY';
  $('script-review').hidden=ir.schema_version!=='4';$('cad-plan').textContent=ir.plan||'';$('cad-code').value=ir.code||'';
  $('repair-panel').hidden=ir.schema_version!=='4';$('repair-consent').checked=false;
  $('repair-provenance').textContent=proposal.summary.startsWith('CORRECTED PROPOSAL:')?'This is an engineering-corrected session. Start fresh to test drawing-only Gemini generation.':'';
  $('summary').textContent=proposal.summary;$('ir').value=JSON.stringify(ir,null,2);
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
  textList($('evidence'),proposal.evidence.map(e=>e.description));textList($('assumptions'),proposal.assumptions.map(a=>a.text));
  $('questions').replaceChildren();$('questions-title').hidden=!proposal.questions.length;
  for(const question of proposal.questions){const label=document.createElement('label');label.textContent=question.text;const input=document.createElement('input');input.dataset.question=question.item_id;input.value=review.answers[question.item_id]||'';input.placeholder='Resolution note; also correct the corresponding dimension';input.oninput=markDirty;label.append(input);$('questions').append(label);}
  textList($('blockers'),review.blockers);buttons();
}
$('ir').oninput=markDirty;$('accept').onchange=buttons;
$('repair-consent').onchange=buttons;
$('repair').onclick=()=>run('Asking Gemini to compare the drawing, prior script and available CAD evidence…',async()=>{
  if(dirty||!$('repair-consent').checked)throw new Error('Save edits and consent to one repair request first.');
  const feedback=$('repair-feedback').value.trim();if(!feedback)throw new Error('Describe what needs correcting.');
  $('repair-consent').checked=false;
  try{
    const data=await post(`/api/sessions/${sessionId}/repair`,{revision:review.revision,digest:review.digest,feedback,allow_api:true});
    clearModel();renderReview(data.review);
    status('Gemini proposed a new revision. Review the changes and assumptions, confirm, then Generate CAD. Nothing was executed or approved by the repair request.');
  }finally{
    try{
      showRepairCounts(await request(`/api/sessions/${sessionId}/repair-status`));
    }catch{$('repair-count').textContent='Request count unavailable. Refresh before another repair.';repairUsed=repairLimit;}
  }
});
$('cad-code').oninput=()=>{try{const edited=JSON.parse($('ir').value);edited.code=$('cad-code').value;$('ir').value=JSON.stringify(edited,null,2);markDirty();}catch{status('Fix Advanced Geometry IR JSON before editing the script.',true);}};
$('mouse-drawing').onclick=()=>run('Loading mouse concept drawing…',async()=>{
  const response=await fetch('/api/mouse-concept');if(!response.ok)throw new Error('Mouse drawing could not be loaded.');
  selectedFile=new File([await response.blob()],'computer_mouse_concept.png',{type:'image/png'});
  sampleSelected=false;$('drawing').value='';clearSession();showSource('/api/mouse-concept',selectedFile.name);
  if($('mode').value!=='claude_script')$('mode').value='gemini_script';$('mode').onchange();
  status('Mouse drawing selected. Choose Gemini or Claude scripting, allow one AI request, then Analyze. Review the returned plan, script and assumptions before confirming.');
});
$('mouse-loft').onclick=()=>run('Preparing mouse cross-sections for review…',async()=>{
  const data=await post('/api/mouse-loft-proposal');
  clearSession();selectedFile=null;sampleSelected=false;$('drawing').value='';
  showSource('/api/mouse-concept','Mouse concept · proposed sections, no pixel analysis');
  sessionId=data.session_id;renderReview(data.review);$('step2').classList.add('active');
  status('Review the eight proposed sections and solid-body assumptions. Edit sections in Advanced Geometry IR, save, then confirm before generating.');
});
$('save').onclick=()=>run('Validating corrections…',async()=>{const ir=JSON.parse($('ir').value),answers={};for(const input of $('questions').querySelectorAll('input'))if(input.value.trim())answers[input.dataset.question]=input.value.trim();const next=await post(`/api/sessions/${sessionId}/revise`,{geometry_ir:ir,answers});renderReview(next);status(next.blockers.length?'Revision saved with blockers. Resolve them before confirmation.':'Corrections saved. Review and confirm this new revision.');});
$('confirm').onclick=()=>run('Recording confirmation for this exact revision…',async()=>{
  if(dirty||!$('accept').checked)throw new Error('Save corrections and accept the current revision first.');
  const next=await post(`/api/sessions/${sessionId}/confirm`,{revision:review.revision,digest:review.digest,accepted_assumptions:review.interpretation.assumptions.map(a=>a.item_id),confirmed:true});renderReview(next);status('Interpretation confirmed. Generate CAD to build and validate the actual solid.');
});
$('generate').onclick=()=>run('Building solid, validating features, checking STEP round-trip and STL…',async()=>{
  const data=await post(`/api/sessions/${sessionId}/generate`), prefix=`/api/sessions/${sessionId}/exports/${data.run}`;
  const mesh=await request(prefix+'/mesh');showMesh(mesh.positions);
  $('dimensions').textContent=data.report.cad.dimensions_mm.map(n=>Number(n.toFixed(3))).join(' × ')+' mm';$('validity').textContent='Valid solid · shape needs review';$('volume').textContent=data.report.cad.volume_mm3.toLocaleString(undefined,{maximumFractionDigits:2})+' mm³';$('model-state').textContent=`Generated revision ${review.revision}`;
  for(const [id,name] of [['download-step','blank.step'],['download-stl','blank.stl'],['download-report','validation.json']])$(id).href=prefix+'/'+name;
  $('download-views').href=prefix+'/model_views.png';$('download-views').hidden=!data.report.model_views;
  $('downloads').hidden=false;$('step3').classList.add('active');status('CAD geometry/export checks passed. Compare the actual model with the drawing; these checks do not establish visual resemblance.');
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
  config=await request('/api/config');$('connection').textContent=[config.key_configured?`Gemini · ${config.model}`:'Gemini key needed',config.claude_configured?`Claude · ${config.claude_model}`:'Claude key needed'].join('  ·  ');
  const saved=new URL(location.href).searchParams.get('session');
  if(saved){
    if(!/^[a-f0-9]{32}$/.test(saved))throw new Error('Invalid saved session link.');
    const restored=await request(`/api/sessions/${saved}`);
    sessionId=saved;renderReview(restored);$('step2').classList.add('active');
    showSource(`/api/sessions/${saved}/drawing`,'Saved session drawing');
    const provider=restored.interpretation.provider;
    $('mode').value=provider.startsWith('claude-script')?'claude_script':provider.startsWith('gemini-script')?'gemini_script':provider.startsWith('mock:missing_depth')?'missing_depth':provider.startsWith('mock:')?'mock':'gemini';$('mode').onchange();
    showRepairCounts(await request(`/api/sessions/${saved}/repair-status`));
    status('Saved review restored. Review the latest revision and assumptions; generation requires its exact confirmation.');
  }
}catch(error){status(error.message,true);}
buttons();
