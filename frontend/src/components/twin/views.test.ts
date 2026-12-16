import { describe, expect, it } from "vitest";
import { mujocoToTwin, twinCamera } from "./views";

describe("twin views", () => {
  it("maps MuJoCo z-up metres to the twin's y-up units", () => {
    expect(mujocoToTwin([0.1, 0.2, 0.3])).toEqual([0.8, expect.closeTo(2.4), -1.6]);
  });

  it("puts the D435i view where the simulator's table camera sits", () => {
    const view = twinCamera("d435i", true);
    expect(view.position[0]).toBeCloseTo(4.96);
    expect(view.position[1]).toBeCloseTo(3.36);
    expect(view.position[2]).toBeCloseTo(0);
    expect(view.target[0]).toBeCloseTo(1.28);
    expect(view.target[1]).toBeCloseTo(0.48);
    expect(view.fov).toBe(50);
  });

  it("keeps the existing orbit framing", () => {
    expect(twinCamera("orbit", true)).toEqual({ position: [3.5, 2.9, 4.3], target: [0.2, 1, 0], fov: 45 });
    expect(twinCamera("orbit", false)).toEqual({ position: [5, 4, 6], target: [1, 1.2, 0], fov: 45 });
  });
});
