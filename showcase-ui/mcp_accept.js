// Acceptance page for chat drafts (MCP_SERVER.md). The only place a draft becomes a result.
const $ = id => document.getElementById(id);
const params = new URLSearchParams(location.search);
const sketch = params.get('sketch') || '', revision = params.get('revision') || '';
const base = `/api/mcp/${encodeURIComponent(sketch)}/${encodeURIComponent(revision)}`;
let draft = null, token = '';

function show(text, kind) { $('draft-status').textContent = text; $('draft-status').className = kind; }

async function load() {
  token = (await (await fetch('/api/config')).json()).token;
  const response = await fetch(base);
  const body = await response.json();
  if (!response.ok) return show(body.detail || 'Draft not found.', 'mcp-bad');
  draft = body;
  $('sketch').textContent = draft.sketch;
  $('revision').textContent = draft.revision;
  $('drawing').src = `/api/mcp/${encodeURIComponent(sketch)}/drawing`;
  $('plan').textContent = draft.plan;
  $('code').textContent = draft.code;
  $('sha').textContent = draft.script_sha256;
  $('content').hidden = false;
  if (draft.status !== 'passed') {
    return show(`This draft failed (${draft.stage}): ${draft.error}. It cannot be accepted.`, 'mcp-bad');
  }
  $('views').src = `${base}/model_views.png`;
  showModel().catch(() => { $('viewer-note').textContent = '3D view unavailable here; the pictures below show the same model.'; });
  const d = draft.dimensions_mm.map(v => v.toFixed(2)).join(' × ');
  $('size').textContent = `X × Y × Z = ${d} mm · volume ${draft.volume_mm3.toFixed(1)} mm³`;
  if (draft.has_overlay) {
    $('overlay').hidden = false;
    $('overlayImg').src = `${base}/drawing_fidelity.png`;
    const row = cells => { const tr = $('scores').insertRow(); cells.forEach(c => { tr.insertCell().textContent = c; }); };
    row(['View', 'Outline score (outer outline only, not proof)']);
    Object.entries(draft.fidelity || {}).forEach(([view, s]) =>
      row([view, s.error ? s.error : `IoU ${s.iou} · 95% edge gap ${s.p95_dev_mm} mm`]));
  }
  if (draft.accepted) { showDownloads(); return show('Already accepted. Files are in outputs/mcp/accepted/.', 'mcp-ok'); }
  show('Review the model below, then accept or close this page.', 'mcp-warn');
  $('confirm').onchange = () => { $('accept').disabled = !$('confirm').checked; };
}

$('accept').onclick = async () => {
  $('accept').disabled = true;
  const response = await fetch(`${base}/accept`, {
    method: 'POST', headers: {'Content-Type': 'application/json', 'X-Showcase-Token': token},
    body: JSON.stringify({script_sha256: draft.script_sha256, accepted: true})});
  const body = await response.json();
  if (!response.ok) { $('accept').disabled = false; return show(body.detail || 'Not accepted.', 'mcp-bad'); }
  show(`Accepted. STEP, STL and the receipt are in outputs/mcp/accepted/${sketch}-rev-${String(draft.revision).padStart(3, '0')}/.`, 'mcp-ok');
  showDownloads();
};

load().catch(() => show('Could not load the draft. Is the local app running?', 'mcp-bad'));

// Rotatable view of the actual exported STL (same three.js build as the main app). Loaded on demand so the
// page still works for review and acceptance when WebGL or the vendored three.js is missing.
async function showModel() {
  const THREE = await import('three');
  const {OrbitControls} = await import('/vendor/examples/jsm/controls/OrbitControls.js');
  const {positions} = await (await fetch(`${base}/mesh`)).json();
  const box = $('viewport3d');
  const renderer = new THREE.WebGLRenderer({antialias: true, alpha: true});
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  box.append(renderer.domElement);
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(35, 1, .01, 100000);
  camera.up.set(0, 0, 1);
  scene.add(new THREE.HemisphereLight(0xe2e9ff, 0x484050, 2.2));
  const light = new THREE.DirectionalLight(0xffffff, 3); light.position.set(60, -80, 150); scene.add(light);
  const fill = new THREE.DirectionalLight(0xa18aff, 1.3); fill.position.set(-80, 30, 60); scene.add(fill);
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.computeVertexNormals();
  const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({color: 0xb7a5fa, roughness: .38, metalness: .12}));
  scene.add(mesh);
  const bounds = new THREE.Box3().setFromObject(mesh), center = bounds.getCenter(new THREE.Vector3());
  const size = bounds.getSize(new THREE.Vector3()), distance = Math.max(size.x, size.y, size.z) * 2.2;
  const grid = new THREE.GridHelper(Math.max(size.x, size.y) * 2.5, 20, 0x4b5064, 0x333b4e);
  grid.rotation.x = Math.PI / 2; grid.position.set(center.x, center.y, bounds.min.z - .2); scene.add(grid);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true; controls.target.copy(center);
  camera.position.copy(center).add(new THREE.Vector3(distance, -distance * 1.2, distance));
  new ResizeObserver(() => { camera.aspect = box.clientWidth / box.clientHeight; camera.updateProjectionMatrix();
                             renderer.setSize(box.clientWidth, box.clientHeight); }).observe(box);
  renderer.setAnimationLoop(() => { controls.update(); renderer.render(scene, camera); });
}

function showDownloads() {
  const box = $('downloads'), files = [['blank.step', 'STEP'], ['blank.stl', 'STL'], ['acceptance_receipt.json', 'receipt']];
  box.textContent = 'Download: ';
  files.forEach(([name, label], i) => {
    const a = document.createElement('a');
    a.href = `/api/mcp/accepted/${encodeURIComponent(sketch)}/${encodeURIComponent(revision)}/${name}`;
    a.textContent = label; a.style.color = 'var(--violet)';
    box.append(...(i ? [' · ', a] : [a]));
  });
  box.hidden = false;
  $('confirm').disabled = true;
  $('accept').disabled = true;
}
