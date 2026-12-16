#!/usr/bin/env python3
"""Standalone MuJoCo <flexcomp> cloth-unfolding prototype (Gate G3).

Tests 2D deformable microfiber cloth physics, calibrated Model 02 cameras
(``realsense`` 480x436 + ``d405`` 640x360), STS3215 servo/slew dynamics,
and a privileged-state DLS-IK top-flap unfold expert without touching ``src/``.

Usage:
    MUJOCO_GL=egl env -u PYTHONPATH .venv/bin/python scripts/sim_cloth_prototype.py \\
        --seeds 5 --render-sheet /tmp/cloth_sheet.png
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import mujoco
import numpy as np
from PIL import Image, ImageDraw

from so101 import JOINT_NAMES
from so101.hardware.safety import SafetyGuard
from so101.simulation.expert import (
    IK_TOLERANCE_M,
    RELAXED_WEIGHT,
    STRAIGHT_DOWN_WEIGHT,
    DlsIk,
    grasp_rotation,
    smoothstep,
)
from so101.simulation.mjcf import MODEL_XML
from so101.simulation.servo import ServoProfile
from so101.simulation.tasks import CONTROL_HZ, READY_POSE
from so101.simulation.units import mjcf_to_suite_array, suite_to_mjcf_array
from so101.simulation.world import (
    GRIPPER_FORCE_LIMIT_NM,
    OFFSCREEN_SIZE,
    look_at_quat,
)

# Model 02 desk & camera framing approximations (refined once Phase B2 extrinsics land).
REALSENSE_EYE_M = (0.60, -0.03, 0.37)
REALSENSE_TARGET_M = (0.22, 0.00, 0.03)
REALSENSE_FOVY_DEG = 46.0
REALSENSE_SIZE = (480, 436)
D405_SIZE = (640, 360)

DEFAULT_TIMESTEP_S = 1.0 / 240.0  # 8 substeps per 30 Hz control tick
CLOTH_NX = 7  # along arm +x (depth away from base): 6 * 0.024 = 14.4 cm
CLOTH_NY = 10  # along arm +y (left-right unfold axis): 9 * 0.024 = 21.6 cm
CLOTH_SPACING_M = 0.024
CLOTH_RADIUS_M = 0.0020  # spacing / radius = 12 >= 5 (no fold locking)
GRIPPER_RELEASE = 60.0  # wide release so microfiber never snags on jaw tips


@dataclass
class EpisodeStats:
    seed: int
    success: bool
    steps: int
    wall_s: float
    area_ratio: float
    top_edge_y_delta_m: float
    final_max_z_mm: float
    top_flap_only: bool
    badqacc: int
    cnstrfull: int
    final_phase: str


def build_cloth_model(
    *,
    passive: bool = True,
    young: float = 2.2e4,
    cloth_mass: float = 0.060,
    cloth_rgba: tuple[float, float, float, float] = (0.90, 0.74, 0.14, 1.0),
    table_rgba: tuple[float, float, float, float] = (0.85, 0.84, 0.82, 1.0),
    arm_kp_scale: float = 1.0,
    realsense_eye: tuple[float, float, float] = REALSENSE_EYE_M,
    realsense_target: tuple[float, float, float] = REALSENSE_TARGET_M,
    realsense_fovy: float = REALSENSE_FOVY_DEG,
) -> mujoco.MjModel:
    """Compile SO-101 + white desk + 2D <flexcomp> yellow cloth."""

    spec = mujoco.MjSpec.from_file(str(MODEL_XML))
    spec.option.integrator = mujoco.mjtIntegrator.mjINT_DISCRETE
    spec.option.solver = mujoco.mjtSolver.mjSOL_NEWTON if passive else mujoco.mjtSolver.mjSOL_CG
    spec.option.timestep = DEFAULT_TIMESTEP_S
    spec.option.iterations = 400
    spec.option.tolerance = 1e-6
    spec.option.cone = (
        mujoco.mjtCone.mjCONE_PYRAMIDAL if passive else mujoco.mjtCone.mjCONE_ELLIPTIC
    )
    spec.option.impratio = 10
    spec.memory = 100 * 1024 * 1024

    # Match real Model 02 white 3D-printed arm + charcoal STS3215 servos.
    for mat in spec.materials:
        is_plastic = (
            mat.name in {"white", "so101_material", "yellow"}
            or "plastic" in mat.name
            or "3d" in mat.name
        )
        if is_plastic:
            mat.rgba = [0.91, 0.91, 0.89, 1.0]
        elif "motor" in mat.name or "sts" in mat.name or "black" in mat.name:
            mat.rgba = [0.16, 0.17, 0.19, 1.0]
    for geom in spec.geoms:
        if geom.meshname:
            if "sts3215" in geom.meshname or "waveshare" in geom.meshname:
                geom.rgba = [0.16, 0.17, 0.19, 1.0]
            else:
                geom.rgba = [0.91, 0.91, 0.89, 1.0]

    spec.actuator("gripper").forcerange = [-GRIPPER_FORCE_LIMIT_NM, GRIPPER_FORCE_LIMIT_NM]
    if arm_kp_scale != 1.0:
        for name in JOINT_NAMES[:5]:
            act = spec.actuator(name)
            base_kp = 998.22 * arm_kp_scale
            act.gainprm[0] = base_kp
            act.biasprm[1] = -base_kp

    spec.visual.global_.offwidth, spec.visual.global_.offheight = OFFSCREEN_SIZE
    spec.visual.headlight.ambient = [0.42, 0.42, 0.42]
    spec.visual.headlight.diffuse = [0.45, 0.45, 0.45]
    spec.visual.headlight.specular = [0.05, 0.05, 0.05]
    spec.add_texture(
        name="room_bg",
        type=mujoco.mjtTexture.mjTEXTURE_SKYBOX,
        builtin=mujoco.mjtBuiltin.mjBUILTIN_GRADIENT,
        rgb1=[0.38, 0.35, 0.31],
        rgb2=[0.18, 0.17, 0.16],
        width=256,
        height=1024,
    )

    world = spec.worldbody
    world.add_light(
        name="overhead",
        type=mujoco.mjtLightType.mjLIGHT_DIRECTIONAL,
        pos=[0.25, -0.15, 1.4],
        dir=[-0.1, 0.08, -1.0],
        diffuse=[0.65, 0.65, 0.63],
        specular=[0.08, 0.08, 0.08],
        castshadow=True,
    )
    world.add_geom(
        name="table",
        type=mujoco.mjtGeom.mjGEOM_BOX,
        size=[0.48, 0.38, 0.02],
        pos=[0.24, 0.0, -0.02],
        rgba=list(table_rgba),
        friction=[1.6, 0.01, 0.001],
        condim=3,
        contype=1,
        conaffinity=1,
    )
    world.add_camera(
        name="realsense",
        pos=list(realsense_eye),
        quat=list(look_at_quat(realsense_eye, realsense_target)),
        fovy=realsense_fovy,
    )

    pstr = "true" if passive else "false"
    r, g, b, a = cloth_rgba
    cloth_xml = f"""
    <mujoco>
      <worldbody>
        <body name="cloth_root" pos="0.245 0.0 0.0025">
          <flexcomp name="cloth" type="grid" dim="2" dof="full"
                    count="{CLOTH_NX} {CLOTH_NY} 1"
                    spacing="{CLOTH_SPACING_M} {CLOTH_SPACING_M} {CLOTH_SPACING_M}"
                    radius="{CLOTH_RADIUS_M}"
                    mass="{cloth_mass}"
                    rgba="{r:.3f} {g:.3f} {b:.3f} {a:.3f}">
            <elasticity young="{young:.1f}" poisson="0.35" thickness="1.4e-3"
                        elastic2d="both" damping="0.018"/>
            <contact selfcollide="auto" passive="{pstr}" condim="4"
                     friction="0.9 0.01 0.001"
                     solref="0.008 1" solimp="0.95 0.99 0.001"/>
          </flexcomp>
        </body>
      </worldbody>
    </mujoco>
    """
    cloth_spec = mujoco.MjSpec.from_string(cloth_xml)
    attach_site = world.add_site(name="cloth_site", pos=[0.0, 0.0, 0.0])
    spec.attach(cloth_spec, prefix="c_", site=attach_site)
    return spec.compile()


def _cloth_grid_indices(model: mujoco.MjModel, rest_xpos: np.ndarray) -> dict[str, Any]:
    """Identify bottom-layer, top-layer, open-edge, and spine vertex indices."""
    ys = np.unique(np.round(rest_xpos[:, 1], 4))
    y_mid = 0.5 * (ys[len(ys) // 2 - 1] + ys[len(ys) // 2])
    y_max = ys[-1]
    y_min = ys[0]
    bot_mask = rest_xpos[:, 1] <= y_mid
    top_mask = ~bot_mask
    open_edge_mask = np.abs(rest_xpos[:, 1] - y_max) < 1e-3
    far_bot_mask = np.abs(rest_xpos[:, 1] - y_min) < 1e-3
    qadrs = np.array(
        [int(model.jnt_qposadr[model.body_jntadr[int(b)]]) for b in model.flex_vertbodyid],
        dtype=int,
    )
    return {
        "y_mid": float(y_mid),
        "bot_mask": bot_mask,
        "top_mask": top_mask,
        "open_edge_idx": np.where(open_edge_mask)[0],
        "far_bot_idx": np.where(far_bot_mask)[0],
        "qadrs": qadrs,
    }


def reset_folded_cloth(
    model: mujoco.MjModel,
    data: mujoco.MjData,
    rng: np.random.Generator,
) -> dict[str, Any]:
    """Reset arm to ready pose and fold cloth into a randomized 2-layer towel."""
    mujoco.mj_resetData(model, data)

    # Read rest grid positions before offsetting.
    mujoco.mj_forward(model, data)
    rest = data.flexvert_xpos.copy()
    grid = _cloth_grid_indices(model, rest)
    y_mid = grid["y_mid"]
    qadrs = grid["qadrs"]

    # Randomize cloth XY center and yaw within reachable workspace.
    dx = float(rng.uniform(-0.025, 0.025))
    dy_off = float(rng.uniform(-0.020, 0.020))
    yaw = math.radians(float(rng.uniform(-15.0, 15.0)))
    cos_y, sin_y = math.cos(yaw), math.sin(yaw)
    cx, cy = float(rest[:, 0].mean()), y_mid

    for i in range(model.nflexvert):
        x0, y0, z0 = rest[i]
        # Fold upper half (y0 > y_mid) back onto lower half (y0 <= y_mid) along -y.
        if y0 > y_mid:
            dist = y0 - y_mid
            y_fold = y_mid - dist
            # Slight lip lift at the open edge matching real microfiber curl.
            z_fold = z0 + 0.0085 + 0.0035 * min(dist / CLOTH_SPACING_M, 1.0)
        else:
            y_fold = y0
            z_fold = z0
        rx = x0 - cx
        ry = y_fold - cy
        x_rot = cx + cos_y * rx - sin_y * ry + dx
        y_rot = cy + sin_y * rx + cos_y * ry + dy_off
        qadr = int(qadrs[i])
        data.qpos[qadr : qadr + 3] = [x_rot - x0, y_rot - y0, z_fold - z0]

    # Set arm to ready pose with small jitter.
    arm_qpos_adrs = np.array([model.jnt_qposadr[model.joint(n).id] for n in JOINT_NAMES])
    ready = np.array([READY_POSE[n] for n in JOINT_NAMES], dtype=float)
    ready[:5] += rng.uniform(-2.0, 2.0, size=5)
    ready_rad = suite_to_mjcf_array(ready)
    data.qpos[arm_qpos_adrs] = ready_rad
    data.ctrl[:6] = ready_rad
    data.qvel[:] = 0.0
    mujoco.mj_forward(model, data)

    # Settle cloth onto the desk for 0.25 s before t = 0.
    for _ in range(round(0.25 / model.opt.timestep)):
        data.ctrl[:6] = ready_rad
        mujoco.mj_step(model, data)
    data.qvel[:] = 0.0
    mujoco.mj_forward(model, data)

    # Record initial folded bounding-box area & open-edge mean y.
    init_xy = data.flexvert_xpos[:, :2]
    init_area = _projected_area(init_xy)
    return {
        **grid,
        "dx": dx,
        "dy": dy_off,
        "yaw_rad": yaw,
        "init_area": init_area,
        "init_open_y": float(data.flexvert_xpos[grid["open_edge_idx"], 1].mean()),
        "arm_qpos_adrs": arm_qpos_adrs,
    }


def _projected_area(xy: np.ndarray) -> float:
    """Convex-hull area of 2D cloth vertices (monotone chain)."""
    pts = sorted({(float(p[0]), float(p[1])) for p in xy})
    if len(pts) < 3:
        return 0.0

    def cross(o: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[tuple[float, float]] = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: list[tuple[float, float]] = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    hull = lower[:-1] + upper[:-1]
    area = 0.0
    for i in range(len(hull)):
        x1, y1 = hull[i]
        x2, y2 = hull[(i + 1) % len(hull)]
        area += x1 * y2 - x2 * y1
    return abs(area) * 0.5


class ClothUnfoldExpert:
    """Privileged-state 6-phase DLS-IK expert for top-flap cloth unfolding."""

    def __init__(
        self,
        model: mujoco.MjModel,
        grid: dict[str, Any],
        rng: np.random.Generator,
    ) -> None:
        self.ik = DlsIk(model)
        self.grid = grid
        self.rng = rng
        self.phase = "approach"
        self.phase_t = 0.0
        self.phase_dur = 1.0
        self.start_joints: np.ndarray | None = None
        self.target_joints: np.ndarray | None = None
        self.p_start = np.zeros(3)
        self.p_end = np.zeros(3)
        self.arc_lift = 0.0
        self.rot_target = grasp_rotation(grid["yaw_rad"])
        self.pinch_pt: np.ndarray = np.zeros(3)
        self.unfold_pt: np.ndarray = np.zeros(3)
        self.pinch_grip = 0.0  # full elliptic-cone pinch on thin 2 mm top flap

    def _solve(self, seed: np.ndarray, pos: np.ndarray, rot: np.ndarray) -> np.ndarray:
        res = self.ik.solve(seed, pos, rot, rotation_weight=STRAIGHT_DOWN_WEIGHT)
        if res.position_error_m > IK_TOLERANCE_M:
            res = self.ik.solve(seed, pos, rot, rotation_weight=RELAXED_WEIGHT)
        return res.joints

    def _enter_joint_move(
        self,
        cur: np.ndarray,
        target: np.ndarray,
        speed_deg_s: float = 55.0,
    ) -> None:
        self.start_joints = cur.copy()
        self.target_joints = target.copy()
        max_delta = float(np.max(np.abs(target[:5] - cur[:5])))
        self.phase_dur = max(0.35, max_delta / speed_deg_s)
        self.phase_t = 0.0

    def _enter_cart_move(
        self,
        cur_pos: np.ndarray,
        end_pos: np.ndarray,
        dur_s: float,
        arc_lift: float = 0.0,
    ) -> None:
        self.p_start = cur_pos.copy()
        self.p_end = end_pos.copy()
        self.arc_lift = arc_lift
        self.phase_dur = max(0.2, dur_s)
        self.phase_t = 0.0

    def step(self, joints: np.ndarray, flex_xpos: np.ndarray, dt: float) -> np.ndarray:
        """Compute next suite-unit joint target (6,) at 30 Hz."""
        open_verts = flex_xpos[self.grid["open_edge_idx"]]
        bot_verts = flex_xpos[self.grid["bot_mask"]]
        # Pick central vertex of open top-flap edge.
        mid_idx = len(open_verts) // 2
        edge_pt = open_verts[mid_idx].copy()
        bot_z_at_edge = float(bot_verts[:, 2].mean())

        # Local cloth axes: +u along cloth +x, +v along cloth +y (unfold direction).
        cos_y, sin_y = math.cos(self.grid["yaw_rad"]), math.sin(self.grid["yaw_rad"])
        unfold_dir = np.array([-sin_y, cos_y, 0.0])

        # Jaws close along cloth +y (unfold_dir): fixed jaw sits 20 mm behind site
        # (just outside the open edge), moving jaw sweeps inward over ONLY the top flap!
        heading = self.grid["yaw_rad"] + math.pi / 2.0
        self.rot_target = grasp_rotation(heading)

        cur_pos, _ = self.ik.forward(joints)

        if self.phase == "approach":
            if self.start_joints is None:
                # Hover 5.5 cm above top-flap open edge with fixed jaw just outside edge.
                hover = edge_pt + 0.014 * unfold_dir + np.array([0.0, 0.0, 0.058])
                tgt = self._solve(joints, hover, self.rot_target)
                tgt[5] = 35.0  # moderate opening so fixed jaw clears bottom layer
                self._enter_joint_move(joints, tgt, speed_deg_s=55.0)
            # _enter_joint_move (above, or on an earlier tick) set both.
            assert self.start_joints is not None and self.target_joints is not None
            self.phase_t += dt
            s = smoothstep(self.phase_t / self.phase_dur)
            cmd = (1.0 - s) * self.start_joints + s * self.target_joints
            cmd[5] = 35.0
            if self.phase_t >= self.phase_dur + 0.12:
                # Place gripperframe so fixed jaw (20 mm behind site) sits right at the
                # open edge (-6 mm outside) and moving jaw closes onto the top flap only.
                # Keep jaw tips (3 mm below site) strictly >= bottom_layer + 4 mm!
                self.pinch_pt = edge_pt + 0.018 * unfold_dir
                tip_z = max(float(edge_pt[2]) - 0.002, bot_z_at_edge + 0.0045)
                self.pinch_pt[2] = tip_z + 0.003
                self._enter_cart_move(cur_pos, self.pinch_pt, dur_s=0.85)
                self.phase = "descend"
            return cmd

        if self.phase == "descend":
            self.phase_t += dt
            s = smoothstep(self.phase_t / self.phase_dur)
            pos = (1.0 - s) * self.p_start + s * self.p_end
            cmd = self._solve(joints, pos, self.rot_target)
            cmd[5] = 35.0
            if self.phase_t >= self.phase_dur + 0.12:
                self.phase = "pinch"
                self.phase_t = 0.0
                self.phase_dur = 0.55
            return cmd

        if self.phase == "pinch":
            self.phase_t += dt
            s = smoothstep(self.phase_t / self.phase_dur)
            cmd = self._solve(joints, self.pinch_pt, self.rot_target)
            cmd[5] = (1.0 - s) * 35.0 + s * self.pinch_grip
            if self.phase_t >= self.phase_dur + 0.15:
                # Compute fold half-width along unfold_dir to place top edge cleanly flat!
                bot_proj = bot_verts[:, :2] @ unfold_dir[:2]
                edge_proj = float(self.pinch_pt[:2] @ unfold_dir[:2])
                half_width = max(float(bot_proj.max()) - edge_proj, 0.095)
                shift = 2.05 * half_width
                self.unfold_pt = self.pinch_pt + shift * unfold_dir
                self.unfold_pt[2] = 0.026
                arc_h = float(self.rng.uniform(0.085, 0.110))
                self._enter_cart_move(cur_pos, self.unfold_pt, dur_s=2.4, arc_lift=arc_h)
                self.phase = "lift_arc"
            return cmd

        if self.phase == "lift_arc":
            self.phase_t += dt
            s = smoothstep(self.phase_t / self.phase_dur)
            pos = (1.0 - s) * self.p_start + s * self.p_end
            pos[2] += self.arc_lift * math.sin(math.pi * s)
            cmd = self._solve(joints, pos, self.rot_target)
            cmd[5] = self.pinch_grip
            if self.phase_t >= self.phase_dur + 0.15:
                self.phase = "release"
                self.phase_t = 0.0
                self.phase_dur = 0.50
            return cmd

        if self.phase == "release":
            self.phase_t += dt
            s = smoothstep(self.phase_t / self.phase_dur)
            # Gently translate +1.5 cm forward while opening wide so cloth drops free.
            rel_pos = self.unfold_pt + (0.015 * s) * unfold_dir
            cmd = self._solve(joints, rel_pos, self.rot_target)
            cmd[5] = (1.0 - s) * self.pinch_grip + s * GRIPPER_RELEASE
            if self.phase_t >= self.phase_dur + 0.25:
                retreat_pos = rel_pos + np.array([0.0, 0.0, 0.08])
                self._enter_cart_move(cur_pos, retreat_pos, dur_s=0.75)
                self.phase = "retreat"
            return cmd

        if self.phase == "retreat":
            self.phase_t += dt
            s = smoothstep(self.phase_t / self.phase_dur)
            pos = (1.0 - s) * self.p_start + s * self.p_end
            cmd = self._solve(joints, pos, self.rot_target)
            cmd[5] = GRIPPER_RELEASE
            if self.phase_t >= self.phase_dur + 0.45:
                self.phase = "done"
            return cmd

        cmd = joints.copy()
        cmd[5] = GRIPPER_RELEASE
        return cmd


def _render_pair(
    renderer: mujoco.Renderer,
    data: mujoco.MjData,
    cam_name: str,
    width: int,
    height: int,
) -> np.ndarray:
    del width, height
    renderer.update_scene(data, camera=cam_name)
    return renderer.render().copy()


def run_episode(
    seed: int,
    *,
    passive: bool = True,
    arm_kp_scale: float = 1.0,
    capture_sheet: Path | None = None,
) -> EpisodeStats:
    rng = np.random.default_rng(seed)
    # Mild visual + physical DR on multi-seed runs.
    young = float(rng.uniform(1.8e4, 3.2e4))
    cloth_mass = float(rng.uniform(0.050, 0.075))
    model = build_cloth_model(
        passive=passive,
        young=young,
        cloth_mass=cloth_mass,
        arm_kp_scale=arm_kp_scale,
    )
    data = mujoco.MjData(model)
    grid = reset_folded_cloth(model, data, rng)
    arm_adrs = grid["arm_qpos_adrs"]

    guard = SafetyGuard()
    init_joints = mjcf_to_suite_array(data.qpos[arm_adrs])
    guard.reset(dict(zip(JOINT_NAMES, init_joints.tolist(), strict=True)))
    servo = ServoProfile(len(JOINT_NAMES))
    servo.reset(data.qpos[arm_adrs])
    expert = ClothUnfoldExpert(model, grid, rng)

    dt_ctrl = 1.0 / CONTROL_HZ
    substeps = round(dt_ctrl / model.opt.timestep)
    max_steps = round(11.0 * CONTROL_HZ)

    # Optional offscreen capture at key phases for visual sign-off.
    # Reuse one EGL renderer to avoid dual-context EGL teardown conflicts.
    captured: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    renderer = mujoco.Renderer(model, height=480, width=640) if capture_sheet is not None else None

    def _snap(label: str) -> None:
        if renderer is not None and label not in captured:
            rs = _render_pair(renderer, data, "realsense", *REALSENSE_SIZE)
            d4 = _render_pair(renderer, data, "wrist_cam", *D405_SIZE)
            captured[label] = (rs, d4)

    _snap("1_start")
    t0 = time.perf_counter()
    bot_init_y = float(data.flexvert_xpos[grid["far_bot_idx"], 1].mean())

    steps = 0
    try:
        for step_idx in range(1, max_steps + 1):
            steps = step_idx
            cur_joints = mjcf_to_suite_array(data.qpos[arm_adrs])
            action = expert.step(cur_joints, data.flexvert_xpos, dt_ctrl)
            action_dict = dict(zip(JOINT_NAMES, action.tolist(), strict=True))
            guarded_dict = guard.clamp(action_dict, dt=dt_ctrl)
            guard.record_actual_command(guarded_dict)
            guarded = np.array([guarded_dict[n] for n in JOINT_NAMES], dtype=float)
            servo.set_goal(suite_to_mjcf_array(guarded))
            for _ in range(substeps):
                data.ctrl[:6] = servo.step(model.opt.timestep)
                mujoco.mj_step(model, data)

            if expert.phase == "pinch" and expert.phase_t >= 0.45:
                _snap("2_pinch")
            elif expert.phase == "lift_arc" and expert.phase_t >= 0.5 * expert.phase_dur:
                _snap("3_mid_arc")
            elif expert.phase == "done":
                break
        _snap("4_final")
    finally:
        if renderer is not None:
            renderer.close()
    wall_s = time.perf_counter() - t0

    if capture_sheet is not None and captured:
        _save_contact_sheet(captured, capture_sheet)

    final_area = _projected_area(data.flexvert_xpos[:, :2])
    area_ratio = final_area / max(grid["init_area"], 1e-6)
    final_open_y = float(data.flexvert_xpos[grid["open_edge_idx"], 1].mean())
    y_delta = final_open_y - grid["init_open_y"]
    bot_final_y = float(data.flexvert_xpos[grid["far_bot_idx"], 1].mean())
    top_flap_only = abs(bot_final_y - bot_init_y) < 0.045
    final_max_z_mm = float(data.flexvert_xpos[:, 2].max() * 1000.0)
    final_mean_z_mm = float(data.flexvert_xpos[:, 2].mean() * 1000.0)
    badqacc = int(data.warning[mujoco.mjtWarning.mjWARN_BADQACC].number)
    cnstrfull = int(data.warning[mujoco.mjtWarning.mjWARN_CNSTRFULL].number)

    success = (
        area_ratio >= 1.55
        and y_delta >= 0.13
        and final_mean_z_mm <= 10.0
        and final_max_z_mm <= 38.0
        and badqacc == 0
        and cnstrfull == 0
    )
    return EpisodeStats(
        seed=seed,
        success=success,
        steps=steps,
        wall_s=wall_s,
        area_ratio=area_ratio,
        top_edge_y_delta_m=y_delta,
        final_max_z_mm=final_max_z_mm,
        top_flap_only=top_flap_only,
        badqacc=badqacc,
        cnstrfull=cnstrfull,
        final_phase=expert.phase,
    )


def _save_contact_sheet(
    captured: dict[str, tuple[np.ndarray, np.ndarray]],
    out_path: Path,
) -> None:
    keys = sorted(captured.keys())
    cols = len(keys)
    tile_w, tile_h = 360, 270
    pad = 8
    header = 26
    sheet = Image.new(
        "RGB",
        (cols * (tile_w + pad) + pad, 2 * (tile_h + header + pad) + pad),
        (18, 22, 28),
    )
    draw = ImageDraw.Draw(sheet)
    for c, label in enumerate(keys):
        rs, d4 = captured[label]
        x = pad + c * (tile_w + pad)
        for row, (cam_label, arr) in enumerate((("realsense", rs), ("d405", d4))):
            y = pad + row * (tile_h + header + pad)
            draw.text((x + 4, y + 4), f"{label} · {cam_label}", fill=(235, 240, 245))
            img = Image.fromarray(arr).resize((tile_w, tile_h), Image.Resampling.LANCZOS)
            sheet.paste(img, (x, y + header))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)


def _run_seed_worker(args_tuple: tuple[int, bool, float, Path | None]) -> EpisodeStats:
    seed, passive, kp_scale, sheet = args_tuple
    return run_episode(seed, passive=passive, arm_kp_scale=kp_scale, capture_sheet=sheet)


def main() -> None:
    ap = argparse.ArgumentParser(description="Gate G3 MuJoCo <flexcomp> cloth-unfold prototype.")
    ap.add_argument("--seeds", type=int, default=5, help="Number of randomized seeds to run.")
    ap.add_argument("--start-seed", type=int, default=0, help="Starting RNG seed.")
    ap.add_argument("--workers", type=int, default=1, help="Parallel worker processes.")
    ap.add_argument(
        "--passive", action="store_true", default=False, help="Use passive flex contact."
    )
    ap.add_argument("--no-passive", dest="passive", action="store_false")
    ap.add_argument("--kp-scale", type=float, default=1.0, help="Scale arm sts3215 kp.")
    ap.add_argument(
        "--render-sheet", type=Path, default=None, help="Save contact sheet for first seed."
    )
    args = ap.parse_args()

    jobs = [
        (
            args.start_seed + idx,
            args.passive,
            args.kp_scale,
            args.render_sheet if idx == 0 else None,
        )
        for idx in range(args.seeds)
    ]
    results: list[EpisodeStats] = []
    if args.workers <= 1:
        for job in jobs:
            st = _run_seed_worker(job)
            results.append(st)
            print(
                f"seed={st.seed:02d} ok={str(st.success):5s} area={st.area_ratio:.2f}x "
                f"dy={st.top_edge_y_delta_m * 100:+5.1f}cm max_z={st.final_max_z_mm:4.1f}mm "
                f"top_only={str(st.top_flap_only):5s} bad={st.badqacc} wall={st.wall_s:.2f}s",
                flush=True,
            )
    else:
        with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
            for st in pool.map(_run_seed_worker, jobs):
                results.append(st)
                print(
                    f"seed={st.seed:02d} ok={str(st.success):5s} area={st.area_ratio:.2f}x "
                    f"dy={st.top_edge_y_delta_m * 100:+5.1f}cm max_z={st.final_max_z_mm:4.1f}mm "
                    f"top_only={str(st.top_flap_only):5s} bad={st.badqacc} wall={st.wall_s:.2f}s",
                    flush=True,
                )

    n_ok = sum(1 for r in results if r.success)
    n_top = sum(1 for r in results if r.top_flap_only)
    n_bad = sum(r.badqacc + r.cnstrfull for r in results)
    summary = {
        "seeds": len(results),
        "success_count": n_ok,
        "success_rate": n_ok / max(len(results), 1),
        "top_flap_only_rate": n_top / max(len(results), 1),
        "mean_area_ratio": float(np.mean([r.area_ratio for r in results])),
        "mean_y_delta_cm": float(np.mean([r.top_edge_y_delta_m * 100 for r in results])),
        "total_warnings": n_bad,
        "mean_wall_s": float(np.mean([r.wall_s for r in results])),
    }
    print("SUMMARY:", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
