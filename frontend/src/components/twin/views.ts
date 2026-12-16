// Twin camera viewpoints. Twin units: the MJCF arm is drawn at scale 8 and
// rotated from MuJoCo's z-up to three.js's y-up, so MuJoCo (x, y, z) metres
// map to (8x, 8z, -8y).

export type TwinView = "orbit" | "d435i";

export interface TwinCamera {
  position: [number, number, number];
  target: [number, number, number];
  fov: number;
}

const TWIN_SCALE = 8;

/** MuJoCo metres (z-up) to twin units (y-up). */
export function mujocoToTwin([x, y, z]: readonly [number, number, number]): [number, number, number] {
  return [x * TWIN_SCALE, z * TWIN_SCALE, -y * TWIN_SCALE];
}

// The table camera (D435i) as the simulator places it (src/so101/simulation/
// world.py FRONT_CAMERA_*), until the measured T_base_d435i from the Phase B
// workspace calibration replaces it.
export const D435I_EYE_M = [0.62, 0.0, 0.42] as const;
export const D435I_TARGET_M = [0.16, 0.0, 0.06] as const;
export const D435I_FOVY_DEG = 50;

export function twinCamera(view: TwinView, fitArm: boolean): TwinCamera {
  if (view === "d435i") {
    return { position: mujocoToTwin(D435I_EYE_M), target: mujocoToTwin(D435I_TARGET_M), fov: D435I_FOVY_DEG };
  }
  return fitArm
    ? { position: [3.5, 2.9, 4.3], target: [0.2, 1, 0], fov: 45 }
    : { position: [5, 4, 6], target: [1, 1.2, 0], fov: 45 };
}
