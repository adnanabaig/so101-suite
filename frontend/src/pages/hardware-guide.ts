export const HARDWARE_LIBRARY = "/assets/hardware-library";
export const NORMA_MANUAL = "https://github.com/norma-core/norma-core/blob/6b494f77fac366a878ae71222458b196f8400dee/hardware/pgripper/Gripper_ElRobot.pdf";

export const CONFIGURATIONS = {
  stock: "Stock follower",
  d405: "Stock + D405 S1",
  "d405-s2": "Stock + D405 S2",
  "d405-fit": "D405 S1 fit test",
  norma: "Norma gripper",
} as const;

export type Configuration = keyof typeof CONFIGURATIONS;

export const GROUPS = {
  base: "Base",
  shoulder: "Shoulder",
  upper_arm: "Upper arm",
  lower_arm: "Lower arm",
  wrist: "Wrist",
  gripper: "Stock gripper",
  moving_jaw_so101_v1: "Moving jaw",
  D405Mount: "D405 S1",
  D405Fit: "Fit-test cradle",
  D405S2: "D405 S2",
  D405Connection: "Camera cable",
  D405Fasteners: "Wrist fasteners",
  NormaTool: "Norma gripper",
} as const;

export interface HardwarePart {
  id: string;
  path: string;
  label: string;
  group: keyof typeof GROUPS;
  color: [number, number, number];
}

interface GuideStep {
  title: string;
  configuration: Configuration;
  parts: string[];
  action: string;
  check: string;
  diagram?: [string, string];
  visibleNorma?: string[];
}

const BASE = ["Norma_base"];
const MOTOR = [...BASE, "Norma_servo"];
const WIRING = [...MOTOR, "Norma_wiring_bracket"];
const JAWS = [...WIRING, "Norma_gear", "Norma_jaw_a", "Norma_jaw_b"];

export const NORMA_STEPS: readonly GuideStep[] = [
  {
    title: "Lay out the kit",
    configuration: "norma",
    parts: ["Norma_base", "Norma_gear", "Norma_jaw_a", "Norma_jaw_b", "Norma_shield_a", "Norma_shield_b", "Norma_wiring_bracket"],
    action: "Lay out one base, one gear, two rack jaws, two shields, and one wire bracket. Stage the reused motor 6, its drive horn and center screw, the separate idler horn, four wrist M3 screws, four gear M3 × 8 screws, and six M2 × 6 self-tappers.",
    check: "With the gear out, slide each jaw through the loose base by hand. Both should glide freely.",
  },
  {
    title: "Remove the stock gripper",
    configuration: "stock",
    parts: ["Follower22", "Follower23", "Follower41"],
    action: "End teleop, confirm torque is off, stop the Suite, support the follower, and disconnect its motor power. Photograph the jaw orientation and cable route. Disconnect the D405 USB cable if fitted, then unplug motor 6 by the connector housing. Support the stock tool while removing its wrist screws. Set the tool on the bench and free motor 6 from it.",
    check: "The motor 5 wrist horn stays on its shaft. Keep the stock fasteners and motor 6 center screw together.",
  },
  {
    title: "Check the wrist screws",
    configuration: "norma",
    parts: ["Follower20", "Norma_base"],
    visibleNorma: BASE,
    action: "Measure usable thread depth in the wrist horn and how far the screw protrudes through the Norma base. Compare the M3 × 8 specified in the manual with the M3 × 6 shown in CAD.",
    check: "Choose the measured length that gives thread engagement and lets the base seat flush before the screws bottom out.",
    diagram: ["screw-fit.png", "Cross section showing screw protrusion through the base and usable depth in the wrist horn"],
  },
  {
    title: "Mount the base and idler",
    configuration: "norma",
    parts: ["Norma_base"],
    visibleNorma: BASE,
    action: "Fasten the base to the motor 5 wrist horn with the four checked M3 screws. Seat the separate idler horn in the pocket shown in the diagram.",
    check: "The base sits flat with no rocking. The idler horn is fully seated.",
    diagram: ["base-idler.png", "Norma drawing showing the four base screws and separate idler horn"],
  },
  {
    title: "Seat motor 6",
    configuration: "norma",
    parts: ["Norma_servo"],
    visibleNorma: MOTOR,
    action: "With power disconnected, remove the center screw and lift the round drive horn off motor 6. Keep both for the later drive-horn step. Reconnect the motor lead and slide the bare servo squarely into its pocket. Fit two M2 × 6 self-tappers at the servo mounting points.",
    check: "The bare servo sits fully in the pocket without distortion. If it binds, pull it back and inspect for leftover support or contact on the case.",
    diagram: ["motor-seat.png", "Norma drawing showing motor 6 sliding into the base"],
  },
  {
    title: "Route and secure the wire",
    configuration: "norma",
    parts: ["Norma_wiring_bracket"],
    visibleNorma: WIRING,
    action: "Lay the motor wire in its route, place the small printed bracket over it, and fit two M2 × 6 self-tappers.",
    check: "The bracket holds the wire without crushing it. Leave slack for the verified wrist-roll travel.",
    diagram: ["wire-bracket.png", "Norma drawing locating the wiring bracket and its two screws"],
  },
  {
    title: "Fit the drive horn",
    configuration: "norma",
    parts: ["Norma_servo"],
    visibleNorma: WIRING,
    action: "Seat the drive horn on the motor 6 spline in the orientation shown. Fit its center screw.",
    check: "The horn sits fully on the spline without wobble.",
    diagram: ["drive-horn.png", "Norma drawing showing the drive horn and center screw on motor 6"],
  },
  {
    title: "Mesh the gear and jaws",
    configuration: "norma",
    parts: ["Norma_gear", "Norma_jaw_a", "Norma_jaw_b"],
    visibleNorma: JAWS,
    action: "Slide the jaws in from opposite sides and mesh both racks at equal insertion. Once the jaws line up, secure the gear to the drive horn with the four checked M3 × 8 screws.",
    check: "The jaw tips meet in the middle. If there is resistance, disengage the gear and check the sliders separately. Avoid forcing the servo gearbox.",
    diagram: ["mesh.png", "Norma drawing showing the two opposed racks, drive gear and attachment screws"],
  },
  {
    title: "Install both rack shields",
    configuration: "norma",
    parts: ["Norma_shield_a", "Norma_shield_b"],
    action: "Fit the two shields using the last two M2 × 6 self-tappers. Use the lower shield details in the diagram. Keep the D405 and the optional camera bracket aside for this installation.",
    check: "Both racks and the motor wire clear the shields.",
    diagram: ["shields.png", "Norma drawing showing two rack shields below the optional camera bracket"],
  },
  {
    title: "Check the fit before power",
    configuration: "norma",
    parts: ["Norma_jaw_a", "Norma_jaw_b"],
    action: "With the arm supported and unpowered, check wrist travel, cable clearance, and the folded pose. Stop at first contact. Record the jaw opening during the free bench check, the new tool mass, and open and folded photos.",
    check: "Requalify the motor 6 zero and travel and verify the new rest path before powered teleop. The stock gripper calibration describes the old tool.",
    diagram: ["jaw-opening.png", "Diagram showing the opening measured between the two inside jaw faces"],
  },
];
