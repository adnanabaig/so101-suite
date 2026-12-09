export const TASK_CAMERA_NAMES = ["realsense", "d405"] as const;
export const OBSERVATION_CAMERA_NAMES = ["obsbot", "camera_1", "camera_2"] as const;

const labels: Record<string, string> = {
  realsense: "D435i · Table view",
  d405: "D405 · Wrist view",
  obsbot: "OBSBOT · Observation",
  camera_1: "icSpring 1 · Auxiliary",
  camera_2: "icSpring 2 · Auxiliary",
};

export function cameraLabel(name: string) {
  return labels[name] ?? name;
}
