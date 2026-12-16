import { Suspense, useEffect, useMemo } from "react";
import { Canvas, useLoader, useThree } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import { Box3, Color, MOUSE, Sphere, Vector3 } from "three";
import { STLLoader } from "three/examples/jsm/loaders/STLLoader.js";
import { HARDWARE_LIBRARY, type HardwarePart } from "../pages/hardware-guide";

interface SceneProps {
  parts: readonly HardwarePart[];
  highlighted: readonly string[];
  hidden: readonly string[];
  focus: readonly string[];
  onSelect: (id: string) => void;
  pan: boolean;
  view?: "d405-fit" | "d405-screws";
}

function Assembly({ parts, highlighted, hidden, focus, onSelect, view }: SceneProps) {
  const paths = useMemo(() => parts.map((part) => `${HARDWARE_LIBRARY}/${part.path}`), [parts]);
  const geometry = useLoader(STLLoader, paths);
  const { camera, controls, invalidate, size } = useThree();
  const bounds = useMemo(() => geometry.map((mesh) => {
    mesh.computeBoundingBox();
    return mesh.boundingBox!;
  }), [geometry]);

  useEffect(() => {
    if (!controls || !("target" in controls) || !(controls.target instanceof Vector3) || !("update" in controls) || typeof controls.update !== "function") return;
    const fit = new Box3();
    parts.forEach((part, index) => {
      if (!focus.length || focus.includes(part.id)) fit.union(bounds[index]);
    });
    if (fit.isEmpty()) return;
    const sphere = fit.getBoundingSphere(new Sphere());
    const vertical = 39 * Math.PI / 360;
    const angle = Math.min(vertical, Math.atan(Math.tan(vertical) * size.width / Math.max(1, size.height)));
    controls.target.copy(sphere.center);
    const direction = view === "d405-fit" ? new Vector3(0.82, 0.07, 1.25) :
      view === "d405-screws" ? new Vector3(0.05, 1.5, 0.32) : new Vector3(1, -1.65, 0.9);
    camera.position.copy(sphere.center).addScaledVector(direction.normalize(), sphere.radius * 1.12 / Math.sin(angle));
    controls.update();
    invalidate();
  }, [bounds, camera, controls, focus, invalidate, parts, size.height, size.width, view]);

  return parts.map((part, index) => (
    <mesh
      key={part.id}
      geometry={geometry[index]}
      visible={!hidden.includes(part.id)}
      onClick={(event) => {
        if (event.delta > 4 || hidden.includes(part.id)) return;
        event.stopPropagation();
        onSelect(part.id);
      }}
    >
      <meshStandardMaterial color={new Color(...part.color)} roughness={0.68}
        emissive={highlighted.includes(part.id) ? "#31838e" : "#000000"} />
    </mesh>
  ));
}

export default function HardwareScene(props: SceneProps) {
  return (
    <Canvas key={props.view} aria-label="Interactive SO-101 CAD model" frameloop="demand" dpr={[1, 1.75]}
      fallback={<p className="p-6 text-sm text-slate-300">WebGL is unavailable. The assembly instructions and print files are below.</p>}
      camera={{ fov: 39, near: 0.5, far: 3000, up: props.view === "d405-fit" ? [0.486, 0.874, 0.014] : [0, 0, 1], position: [280, -450, 300] }}>
      <color attach="background" args={["#10151c"]} />
      <hemisphereLight args={["#e4f2ff", "#647183", 2.4]} />
      <directionalLight position={[-80, -160, 320]} intensity={2.6} />
      {props.view !== "d405-fit" && <gridHelper args={[420, 21, "#3c5166", "#263441"]} rotation={[Math.PI / 2, 0, 0]} />}
      <OrbitControls makeDefault minDistance={12} maxDistance={1400}
        mouseButtons={{ LEFT: props.pan ? MOUSE.PAN : MOUSE.ROTATE, MIDDLE: MOUSE.DOLLY, RIGHT: MOUSE.PAN }} />
      <Suspense fallback={null}>
        <Assembly {...props} />
      </Suspense>
    </Canvas>
  );
}
