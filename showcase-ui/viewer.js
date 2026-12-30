// Rotatable view of the exported STL of a built model.
import * as THREE from 'three';
import {OrbitControls} from '/vendor/examples/jsm/controls/OrbitControls.js';

export function createViewer(container) {
  const renderer = new THREE.WebGLRenderer({antialias: true, alpha: true});
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  container.append(renderer.domElement);
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(32, 1, .1, 100000), controls = new OrbitControls(camera, renderer.domElement);
  camera.up.set(0, 0, 1); controls.enableDamping = true;
  scene.add(new THREE.HemisphereLight(0xffffff, 0x8b97a3, 2.1));
  for (const [color, power, ...at] of [[0xffffff, 2.2, 60, -90, 150], [0xdfeaf7, .9, -90, 40, 50]]) {
    const light = new THREE.DirectionalLight(color, power); light.position.set(...at); scene.add(light);
  }
  let mesh = null, edges = null, grid = null;
  const drop = item => { if (item) { scene.remove(item); item.geometry.dispose(); item.material.dispose(); } };
  function resize() {
    const {clientWidth: w, clientHeight: h} = container;
    if (!w || !h) return;
    camera.aspect = w / h; camera.updateProjectionMatrix(); renderer.setSize(w, h);
  }
  new ResizeObserver(resize).observe(container);
  renderer.setAnimationLoop(() => { if (container.clientWidth) { controls.update(); renderer.render(scene, camera); } });

  const viewer = {
    fit() {
      if (!mesh) return;
      const sphere = new THREE.Box3().setFromObject(mesh).getBoundingSphere(new THREE.Sphere());
      const half = Math.min(camera.fov / 2, Math.atan(Math.tan(camera.fov * Math.PI / 360) * camera.aspect) * 180 / Math.PI) * Math.PI / 180;
      controls.target.copy(sphere.center);
      camera.position.copy(sphere.center).add(new THREE.Vector3(1, -1.35, .95).normalize().multiplyScalar(sphere.radius * 1.12 / Math.sin(half)));
      camera.near = sphere.radius / 100; camera.far = sphere.radius * 100; camera.updateProjectionMatrix();
      controls.update();
    },
    show(positions) {
      drop(mesh); drop(edges); drop(grid);
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
      geometry.computeVertexNormals();
      mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({color: 0x9fb2c5, roughness: .55, metalness: .15, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1}));
      edges = new THREE.LineSegments(new THREE.EdgesGeometry(geometry, 25), new THREE.LineBasicMaterial({color: 0x24323f}));
      const box = new THREE.Box3().setFromObject(mesh), size = box.getSize(new THREE.Vector3()), centre = box.getCenter(new THREE.Vector3());
      const step = 10 ** Math.floor(Math.log10(Math.max(size.x, size.y))), cells = Math.ceil(Math.max(size.x, size.y) * 1.8 / step);
      grid = new THREE.GridHelper(cells * step, cells, 0xa3afbb, 0xc0cad3);
      grid.rotation.x = Math.PI / 2; grid.position.set(centre.x, centre.y, box.min.z - size.z * .002 - .01);
      scene.add(mesh, edges, grid);
      resize(); viewer.fit();
    },
    wireframe() { if (mesh) mesh.material.wireframe = !mesh.material.wireframe; return !!mesh?.material.wireframe; },
  };
  return viewer;
}
