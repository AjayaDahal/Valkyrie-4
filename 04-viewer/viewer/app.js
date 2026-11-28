import * as THREE from 'three';
import { OrbitControls } from './vendor/addons/OrbitControls.js';
import { STLLoader } from './vendor/addons/STLLoader.js';

const byId = id => document.getElementById(id);

async function read(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`Could not load ${url.split('/').pop()}`);
  return response.text();
}

// The supplied OBJ uses triangular faces and assigns a material to each group.
async function loadAssembly(catalog) {
  const [obj, mtl] = await Promise.all([read(catalog.assembly), read(catalog.materials)]);
  const colors = new Map();
  let material;
  for (const line of mtl.split('\n')) {
    const [key, ...args] = line.trim().split(/\s+/);
    if (key === 'newmtl') material = args[0];
    if (key === 'Kd') colors.set(material, new THREE.Color(...args.map(Number), THREE.SRGBColorSpace));
  }
  const vertices = [];
  const groups = new Map();
  for (const line of obj.split('\n')) {
    const [key, ...args] = line.trim().split(/\s+/);
    if (key === 'v') vertices.push(args.map(Number));
    if (key === 'usemtl') {
      material = args[0];
      if (!groups.has(material)) groups.set(material, []);
    }
    if (key === 'f') {
      for (const index of args) groups.get(material).push(...vertices[Number(index) - 1]);
    }
  }
  const assembly = new THREE.Group();
  for (const [name, positions] of groups) {
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
    geometry.computeVertexNormals();
    const mesh = new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({color: colors.get(name)}));
    mesh.name = name.replaceAll('_', ' ');
    assembly.add(mesh);
  }
  return assembly;
}

async function start() {
  const host = byId('scene');
  const renderer = new THREE.WebGLRenderer({alpha: true, antialias: true});
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  host.append(renderer.domElement);
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 10000);
  camera.up.set(0, 0, 1);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  scene.add(new THREE.HemisphereLight(0xffffff, 0xb2bdcc, 2.1));
  const key = new THREE.DirectionalLight(0xffffff, 2.4);
  key.position.set(-4,-5,8);
  scene.add(key);
  const catalog = JSON.parse(await read('manifest.json'));
  const assembly = await loadAssembly(catalog);
  const models = [{label:'Voron 2.4 StealthChanger', url:catalog.assemblySTL}, ...catalog.parts];
  const select = byId('model');
  models.forEach((model, index) => select.add(new Option(model.label, index)));
  const cache = new Map([[0, Promise.resolve(assembly)]]);
  const center = new THREE.Vector3();
  let active;
  let radius = 1;
  let direction = [1,-1,0.75];
  function frame() {
    const halfAngle = THREE.MathUtils.degToRad(camera.fov / 2);
    const limit = Math.min(halfAngle, Math.atan(Math.tan(halfAngle) * camera.aspect));
    controls.target.copy(center);
    camera.position.fromArray(direction).normalize().multiplyScalar(1.08 * radius / Math.sin(limit)).add(center);
    controls.update();
  }
  function resize() {
    renderer.setSize(host.clientWidth, host.clientHeight);
    camera.aspect = host.clientWidth / host.clientHeight;
    camera.updateProjectionMatrix();
    frame();
  }
  new ResizeObserver(resize).observe(host);
  for (const [name, vector] of Object.entries({Isometric:[1,-1,0.75], Front:[0,-1,0], Right:[1,0,0], Top:[0,-0.0001,1]})) {
    const button = document.createElement('button');
    button.textContent = name;
    button.onclick = () => { direction = vector; frame(); };
    byId('views').append(button);
  }
  for (const mesh of assembly.children) {
    const label = document.createElement('label');
    const input = document.createElement('input');
    input.type = 'checkbox';
    input.checked = true;
    input.onchange = () => { mesh.visible = input.checked; };
    const swatch = document.createElement('i');
    swatch.style.background = '#' + mesh.material.color.getHexString();
    label.append(input, swatch, mesh.name);
    byId('materials').append(label);
  }
  const loader = new STLLoader();
  async function show() {
    const index = Number(select.value);
    const model = models[index];
    byId('size').textContent = 'Loading model…';
    if (!cache.has(index)) cache.set(index, loader.loadAsync(model.url).then(geometry =>
      new THREE.Mesh(geometry, new THREE.MeshStandardMaterial({color:0xe55341}))));
    let next;
    try {
      next = await cache.get(index);
    } catch (error) {
      cache.delete(index);
      if (Number(select.value) === index) byId('size').textContent = error.message;
      return;
    }
    if (Number(select.value) !== index) return;
    if (active) scene.remove(active);
    active = next;
    scene.add(active);
    const bounds = new THREE.Box3().setFromObject(active);
    bounds.getCenter(center);
    const size = bounds.getSize(new THREE.Vector3());
    radius = size.length() / 2;
    byId('size').textContent = size.toArray().map(v => Number(v.toFixed(1))).join(' × ') + ' mm';
    byId('name').textContent = model.label;
    byId('mode').textContent = index ? 'PRINTABLE PART' : 'ASSEMBLY';
    byId('download').href = model.url;
    byId('layers').hidden = index !== 0;
    frame();
  }
  select.onchange = show;
  byId('spin').onchange = e => { controls.autoRotate = e.target.checked; };
  resize();
  await show();
  renderer.setAnimationLoop(() => { controls.update(); renderer.render(scene, camera); });
}

start().catch(error => { byId('size').textContent = error.message; });
