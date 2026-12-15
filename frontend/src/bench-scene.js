import {
  AmbientLight, Box3, CapsuleGeometry, CylinderGeometry, DirectionalLight, Group, Mesh,
  MeshStandardMaterial, PerspectiveCamera, Scene, TorusGeometry, Vector3, WebGLRenderer,
} from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

export async function openScene(host, options) {
  const renderer = new WebGLRenderer({ alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
  const canvas = renderer.domElement;
  canvas.setAttribute("aria-hidden", "true");
  const scene = new Scene();
  const camera = new PerspectiveCamera(31, 1, .01, 30);
  const root = new Group();
  const ambient = new AmbientLight(0xffffff, 1.65);
  const key = new DirectionalLight(0xffeed8, 3.4);
  const rim = new DirectionalLight(0xdeefff, 3.6);
  rim.position.set(-2, 1.6, -3);
  scene.add(root, ambient, key, rim);
  const loader = new GLTFLoader();
  let bike, bell, lamp;
  try {
    [bike, bell, lamp] = await Promise.all(["city", "bell", "lamp"].map(async (id) =>
      (await loader.loadAsync("/bench/" + id + ".glb")).scene));
  } catch (error) {
    renderer.dispose();
    throw error;
  }

  const fitSize = (model, length) => {
    const box = new Box3().setFromObject(model);
    const dims = box.getSize(new Vector3());
    const scale = length / Math.max(dims.x, dims.y, dims.z);
    model.position.copy(box.getCenter(new Vector3()).multiplyScalar(-scale));
    model.scale.setScalar(scale);
    const group = new Group();
    if (dims.z > dims.x) group.rotation.y = Math.PI / 2;
    group.add(model);
    return group;
  };
  const frame = fitSize(bike, 2.6);
  // The bike, bell and lamp are all authored in metres.
  for (const item of [bell, lamp]) item.scale.setScalar(bike.scale.x);
  const mesh = (geometry, color, metalness = .35) =>
    new Mesh(geometry, new MeshStandardMaterial({ color, metalness, roughness: .36 }));

  const bottle = new Group();
  const body = mesh(new CapsuleGeometry(.055, .132, 6, 16), 0xc8dc68, .05);
  const cap = mesh(new CylinderGeometry(.043, .043, .028, 16), 0x2b3235);
  const cage = mesh(new TorusGeometry(.059, .009, 8, 16), 0x333e40);
  cap.position.y = .125;
  cage.rotation.x = Math.PI / 2;
  bottle.add(body, cap, cage);
  bottle.rotation.z = -.52;

  const at = (x, y, z) => new Vector3(x, y, z).multiplyScalar(bike.scale.x)
    .add(bike.position).applyEuler(frame.rotation);
  const mounts = [
    ["bell", bell, at(.809, 1.04, .165), new Vector3(.72, .21, .65)],
    ["lamp", lamp, at(.879, 1.018, .055), new Vector3(.85, .24, .25)],
    ["bottle", bottle, new Vector3(.23, -.13, .10), new Vector3(-.36, -.12, 1.10)],
  ];
  root.add(frame, ...mounts.map(([, model]) => model));

  const start = performance.now();
  const openingLength = options.startedAt === undefined ? 0 : Math.max(0, Math.min(1500, options.startedAt + 2300 - start));
  const point = new Vector3();
  let pending = 0;
  let angle = 0;
  let lastMounted = new Set();
  let focus;
  let lastFocus;
  let viewWidth = 0, viewHeight = 0;
  const entries = new Map();
  const ease = (t) => {
    const progress = Math.max(0, Math.min(1, t));
    return progress * progress * (3 - 2 * progress);
  };
  const queue = () => { if (!pending) pending = requestAnimationFrame(draw); };
  function draw(now) {
    pending = 0;
    const state = options.current();
    const age = now - start;
    const progress = openingLength && !state.reduced ? ease(age / openingLength) : 1;
    if (state.focus !== lastFocus) {
      focus = state.focus ? { id: state.focus, start: now } : undefined;
      lastFocus = state.focus;
    }
    const focusAge = now - (focus?.start ?? -2000);
    const target = mounts.find(([id]) => id === focus?.id)?.[2];
    const close = !state.reduced && target ? ease(focusAge / 300) * ease((1250 - focusAge) / 520) : 0;

    const width = host.clientWidth, height = host.clientHeight;
    if (!width || !height) return;
    if (width !== viewWidth || height !== viewHeight) {
      renderer.setSize(width, height, false);
      viewWidth = width;
      viewHeight = height;
    }
    camera.aspect = width / height;
    root.rotation.y = angle + .11 - (1 - progress) * .94 + close * .16;
    const pivot = new Vector3(.49 * (1 - progress), .08 - .13 * (1 - progress), 0);
    if (close) pivot.lerp(point.copy(target).applyEuler(root.rotation), .72 * close);
    const base = Math.max(3.58, 5.48 / camera.aspect);
    const sweep = 1 - progress;
    camera.position.set(pivot.x + .05 + sweep * .94, pivot.y + .43 - sweep * .91,
      base * (1 - sweep * .44 - close * .18));
    camera.lookAt(pivot);
    camera.updateProjectionMatrix();
    ambient.intensity = .62 + 1.25 * progress;
    key.intensity = .40 + 3.43 * ease(progress * 1.4);
    key.position.set(-4.4 + 6.4 * progress, 3.1, 3);
    rim.intensity = 6.2 - 3.5 * progress;
    for (const [id, model, origin, entry] of mounts) {
      model.visible = state.mounted.has(id);
      if (!model.visible) entries.delete(id);
      if (model.visible && !lastMounted.has(id) && !state.reduced) entries.set(id, now);
      const entryTime = entries.get(id);
      const amount = state.reduced || entryTime === undefined ? 0 : 1 - ease((now - entryTime) / 480);
      if (amount === 0) entries.delete(id);
      model.position.copy(origin).addScaledVector(entry, amount);
    }
    renderer.render(scene, camera);
    for (const [id, , origin] of mounts) {
      point.copy(origin).applyEuler(root.rotation).project(camera);
      options.anchor(id, (point.x + 1) * 50, (1 - point.y) * 50);
    }
    host.dataset.opening = String(progress < 1);
    lastMounted = state.mounted;
    if (progress < 1 || entries.size || focusAge < 1250) queue();
  }

  host.append(canvas);
  const observer = new ResizeObserver(queue);
  observer.observe(host);
  const lost = (event) => { event.preventDefault(); options.lost(); };
  canvas.addEventListener("webglcontextlost", lost);
  canvas.addEventListener("pointerdown", (event) => {
    const startX = event.clientX, startAngle = angle;
    canvas.setPointerCapture(event.pointerId);
    canvas.onpointermove = (move) => { angle = startAngle + (move.clientX - startX) * .012; queue(); };
  });
  canvas.onlostpointercapture = () => { canvas.onpointermove = null; };
  draw(performance.now());
  return {
    update: queue,
    rotate() { angle += Math.PI / 6; queue(); },
    dispose() {
      cancelAnimationFrame(pending);
      observer.disconnect();
      canvas.removeEventListener("webglcontextlost", lost);
      scene.traverse((node) => {
        if (!node.isMesh) return;
        node.geometry.dispose();
        const materials = Array.isArray(node.material) ? node.material : [node.material];
        for (const material of materials) {
          for (const value of Object.values(material)) if (value?.isTexture) value.dispose();
          material.dispose();
        }
      });
      renderer.dispose();
      canvas.remove();
      delete host.dataset.opening;
    },
  };
}
