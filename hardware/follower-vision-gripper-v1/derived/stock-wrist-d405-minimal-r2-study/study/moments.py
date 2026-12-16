"""Gravity moment about wrist_flex and shoulder_lift from the camera + bracket + plug share (R3 frame, mm).
Joint axes from MuJoCo (joints.npz): both ~parallel to R3 Z. Worst case over arm pose = m g x perpendicular
distance from the axis (lever horizontal). wrist_roll rotates the payload about the roll axis (Y line through
(0.9, *, -24.0)), so the roll-worst lever uses the radial distance from the roll axis."""
import numpy as np
J = np.load("joints.npz")
G = 9.81e-3   # N per g


def perp(p, axis_p, axis_a):
    d = p - axis_p
    return np.linalg.norm(d - (d @ axis_a) * axis_a)


def moments(parts):
    """parts: list of (mass_g, cg_R3)"""
    m = sum(w for w, _ in parts)
    cg = sum(w * np.asarray(c, float) for w, c in parts) / m
    out = dict(mass_g=m, cg=cg)
    for j in ("wrist_flex", "shoulder_lift"):
        p, a = J[j + "_p"], J[j + "_a"]
        out[j + "_lever_roll0"] = perp(cg, p, a)
        # roll worst: CG swings on a circle about the roll axis
        rp, ra = J["wrist_roll_p"], J["wrist_roll_a"]
        dr = cg - rp; along = (dr @ ra) * ra; rad = np.linalg.norm(dr - along)
        lev = max(perp(rp + along + rad * np.array([np.cos(t), 0, np.sin(t)]), p, a) for t in np.linspace(0, 2 * np.pi, 361))
        out[j + "_lever_rollworst"] = lev
        out[j + "_Nmm_roll0"] = m * G * out[j + "_lever_roll0"]
        out[j + "_Nmm_rollworst"] = m * G * lev
    return out
