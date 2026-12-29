from __future__ import annotations

import math
from pathlib import Path
import sys
import unittest

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.character_studio.rig_solvers import (
    CANONICAL_LIMB_CHAINS,
    CANONICAL_NECK_SEAM_BONES,
    CANONICAL_TWIST_BONE_PARENTS,
    best_four_qp,
    decompose_swing_twist,
    drive_twist_swing_helper,
    factor_skin_ldlt,
    mirror_quat_x,
    reduce_vertex_weights_pose_aware,
    repair_degenerate_tangents,
    solve_foot_lock_lift,
    solve_joint_translation_residuals,
    solve_swing_rbf_weights,
    solve_two_bone_limb_ik,
)


def _quat_axis_angle(axis: tuple[float, float, float], angle_rad: float) -> tuple[float, float, float, float]:
    ax, ay, az = axis
    norm = math.sqrt(ax * ax + ay * ay + az * az)
    half = 0.5 * angle_rad
    s = math.sin(half) / norm
    return (ax * s, ay * s, az * s, math.cos(half))


def _quat_mul(
    a: tuple[float, float, float, float], b: tuple[float, float, float, float]
) -> tuple[float, float, float, float]:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def _quat_rotate(
    q: tuple[float, float, float, float], v: tuple[float, float, float]
) -> tuple[float, float, float]:
    qv = (v[0], v[1], v[2], 0.0)
    qc = (-q[0], -q[1], -q[2], q[3])
    r = _quat_mul(_quat_mul(q, qv), qc)
    return (r[0], r[1], r[2])


def _quat_angle_rad(
    a: tuple[float, float, float, float], b: tuple[float, float, float, float]
) -> float:
    if a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3] < 0.0:
        b = (-b[0], -b[1], -b[2], -b[3])
    diff_norm = math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(4)))
    sum_norm = math.sqrt(sum((a[i] + b[i]) ** 2 for i in range(4)))
    return 4.0 * math.atan2(diff_norm, sum_norm)


def _translation_mat(dx: float, dy: float, dz: float) -> list[list[float]]:
    return [
        [1.0, 0.0, 0.0, dx],
        [0.0, 1.0, 0.0, dy],
        [0.0, 0.0, 1.0, dz],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _blend_mat(
    m0: list[list[float]], m1: list[list[float]], alpha: float
) -> list[list[float]]:
    beta = 1.0 - alpha
    return [
        [beta * m0[r][c] + alpha * m1[r][c] for c in range(4)]
        for r in range(4)
    ]


def _eval_lbs_rmse(
    rest_pos: tuple[float, float, float],
    ref_ids: list[str],
    ref_w: list[float],
    cand_ids: list[str],
    cand_w: list[float],
    poses: dict[str, list[list[list[float]]]],
) -> float:
    n_poses = len(next(iter(poses.values())))
    x, y, z = rest_pos

    def _apply(mat: list[list[float]]) -> tuple[float, float, float]:
        return (
            mat[0][0] * x + mat[0][1] * y + mat[0][2] * z + mat[0][3],
            mat[1][0] * x + mat[1][1] * y + mat[1][2] * z + mat[1][3],
            mat[2][0] * x + mat[2][1] * y + mat[2][2] * z + mat[2][3],
        )

    sq_err = 0.0
    for p in range(n_poses):
        rx = ry = rz = 0.0
        for bid, w in zip(ref_ids, ref_w):
            px, py, pz = _apply(poses[bid][p])
            rx += w * px
            ry += w * py
            rz += w * pz
        cx = cy = cz = 0.0
        for bid, w in zip(cand_ids, cand_w):
            px, py, pz = _apply(poses[bid][p])
            cx += w * px
            cy += w * py
            cz += w * pz
        sq_err += (cx - rx) ** 2 + (cy - ry) ** 2 + (cz - rz) ** 2
    return math.sqrt(sq_err / n_poses)


class TestRigSolvers(unittest.TestCase):
    def test_quaternion_distance_measures_shortest_rotation_in_radians(self) -> None:
        identity = (0.0, 0.0, 0.0, 1.0)
        for angle in (math.pi / 2, 1.5e-5, math.pi, 0.0):
            rotation = _quat_axis_angle((0.0, 0.0, 1.0), angle)
            self.assertAlmostEqual(_quat_angle_rad(identity, rotation), angle, delta=1e-12)
            self.assertAlmostEqual(_quat_angle_rad(identity, tuple(-x for x in rotation)), angle, delta=1e-12)

    def test_canonical_56_plus_8_tables(self) -> None:
        self.assertEqual(len(CANONICAL_TWIST_BONE_PARENTS), 8)
        self.assertEqual(CANONICAL_TWIST_BONE_PARENTS["leftLowerArmTwist"], "leftLowerArm")
        self.assertIn("neck", CANONICAL_NECK_SEAM_BONES)
        self.assertEqual(CANONICAL_LIMB_CHAINS["left_leg"], ("leftUpperLeg", "leftLowerLeg", "leftFoot"))

    def test_pose_aware_qp_beats_naive_top4(self) -> None:
        rest_pos = (0.14, 0.04, 1.36)
        bone_ids = [
            "upperChest",
            "neck",
            "leftShoulder",
            "leftUpperArm",
            "leftUpperArmTwist",
            "head",
        ]
        raw_weights = [0.30, 0.26, 0.16, 0.12, 0.09, 0.07]
        m0_seq = [
            _translation_mat(0.02 * k, 0.01 * math.sin(k), -0.01 * k)
            for k in range(6)
        ]
        m1_seq = [
            _translation_mat(-0.01 * k, 0.03 * math.cos(k), 0.02 * k)
            for k in range(6)
        ]
        poses = {
            "upperChest": m0_seq,
            "neck": m1_seq,
            "leftShoulder": [_blend_mat(m0, m1, 0.45) for m0, m1 in zip(m0_seq, m1_seq)],
            "leftUpperArm": [_blend_mat(m0, m1, 0.75) for m0, m1 in zip(m0_seq, m1_seq)],
            "leftUpperArmTwist": [
                _translation_mat(0.0, 0.25 * math.sin(1.1 * k + 0.5), 0.18 * math.cos(k))
                for k in range(6)
            ],
            "head": [
                _translation_mat(0.22 * math.cos(0.9 * k), -0.14 * math.sin(k), 0.20 * math.sin(1.3 * k))
                for k in range(6)
            ],
        }
        naive_ids = bone_ids[:4]
        naive_sum = sum(raw_weights[:4])
        naive_w = [w / naive_sum for w in raw_weights[:4]]
        naive_rmse = _eval_lbs_rmse(rest_pos, bone_ids, raw_weights, naive_ids, naive_w, poses)

        qp_ids, qp_w = reduce_vertex_weights_pose_aware(rest_pos, bone_ids, raw_weights, poses)
        qp_rmse = _eval_lbs_rmse(rest_pos, bone_ids, raw_weights, qp_ids, qp_w, poses)

        self.assertLessEqual(len(qp_ids), 4)
        self.assertAlmostEqual(sum(qp_w), 1.0, delta=1e-6)
        self.assertTrue(all(w >= 0.0 for w in qp_w))
        self.assertGreater(naive_rmse, 0.02)
        self.assertLess(qp_rmse, 1e-4)

        seam_ids, seam_w = reduce_vertex_weights_pose_aware(
            rest_pos, bone_ids, raw_weights, poses, neck_seam_penalty=25.0
        )
        self.assertLessEqual(len(seam_ids), 4)
        self.assertAlmostEqual(sum(seam_w), 1.0, delta=1e-6)
        seam_map = dict(zip(seam_ids, seam_w))
        qp_map = dict(zip(qp_ids, qp_w))
        self.assertLess(abs(seam_map.get("upperChest", 0.0) - 0.30), abs(qp_map.get("upperChest", 0.0) - 0.30))

    def test_best_four_qp_exact_simplex_faces(self) -> None:
        g = [
            [2.0, 0.0, 0.0, 0.0, 0.0],
            [0.0, 4.0, 0.0, 0.0, 0.0],
            [0.0, 0.0, 8.0, 0.0, 0.0],
            [0.0, 0.0, 0.0, 8.0, 0.0],
            [0.0, 0.0, 0.0, 0.0, 100.0],
        ]
        w = best_four_qp(g, 5)
        self.assertEqual(len(w), 5)
        self.assertAlmostEqual(sum(w), 1.0, delta=1e-9)
        self.assertEqual(w[4], 0.0)
        self.assertAlmostEqual(w[0], 0.5, delta=1e-9)
        self.assertAlmostEqual(w[1], 0.25, delta=1e-9)
        self.assertAlmostEqual(w[2], 0.125, delta=1e-9)
        self.assertAlmostEqual(w[3], 0.125, delta=1e-9)

    def test_ldlt_joint_translation_residuals_and_clamp(self) -> None:
        true_deltas = [
            (0.0032, -0.0018, 0.0014),
            (-0.0024, 0.0029, -0.0011),
            (0.0015, 0.0022, 0.0030),
            (-0.0019, -0.0025, 0.0017),
        ]
        weights_sparse: list[list[tuple[int, float]]] = []
        target_deltas: list[tuple[float, float, float]] = []
        for idx in range(80):
            j0 = idx % 4
            j1 = (idx + 1) % 4
            w0 = 0.75 if idx % 3 else 1.0
            row = [(j0, w0)] if w0 == 1.0 else [(j0, w0), (j1, 1.0 - w0)]
            weights_sparse.append(row)
            dx = sum(w * true_deltas[j][0] for j, w in row)
            dy = sum(w * true_deltas[j][1] for j, w in row)
            dz = sum(w * true_deltas[j][2] for j, w in row)
            target_deltas.append((dx, dy, dz))

        solved = solve_joint_translation_residuals(weights_sparse, target_deltas, n_joints=4, max_delta_m=0.008)
        self.assertEqual(len(solved), 4)
        for est, truth in zip(solved, true_deltas):
            err = math.dist(est, truth)
            self.assertLess(err, 1e-4)

        extreme_targets = [(0.25, -0.18, 0.30) for _ in target_deltas]
        clamped = solve_joint_translation_residuals(weights_sparse, extreme_targets, n_joints=4, max_delta_m=0.008)
        for vec in clamped:
            mag = math.sqrt(vec[0] ** 2 + vec[1] ** 2 + vec[2] ** 2)
            self.assertLessEqual(mag, 0.008 + 1e-9)
            self.assertGreater(mag, 0.0079)

        spd = [[4.0, 1.0], [1.0, 3.0]]
        solve_exact = factor_skin_ldlt(spd, reg_scale=1.0, reg_diag=0.0)
        rhs = [(5.0, 9.0, -2.0), (4.0, 7.0, 1.0)]
        sol = solve_exact(rhs)
        for c in range(3):
            self.assertAlmostEqual(4.0 * sol[0][c] + 1.0 * sol[1][c], rhs[0][c], delta=1e-11)
            self.assertAlmostEqual(1.0 * sol[0][c] + 3.0 * sol[1][c], rhs[1][c], delta=1e-11)

    def test_swing_rbf_twist_invariance_and_forearm_twist_helper(self) -> None:
        drivers = [
            (0.0, 0.0, 0.0, 1.0),
            _quat_axis_angle((0.0, 1.0, 0.0), math.radians(60.0)),
            _quat_axis_angle((0.0, 0.0, 1.0), math.radians(70.0)),
            _quat_axis_angle((0.0, -1.0, 0.0), math.radians(55.0)),
        ]
        for idx, pose in enumerate(drivers):
            w_exact = solve_swing_rbf_weights(drivers, pose, radius_rad=0.6)
            self.assertAlmostEqual(w_exact[idx], 1.0, delta=1e-5)
            for j, val in enumerate(w_exact):
                if j != idx:
                    self.assertLess(val, 1e-5)

        query_swing = _quat_axis_angle((0.0, 0.6, 0.8), math.radians(40.0))
        base_w = solve_swing_rbf_weights(drivers, query_swing, radius_rad=0.6)
        for twist_deg in (45.0, -110.0, 155.0):
            twisted = _quat_mul(query_swing, _quat_axis_angle((1.0, 0.0, 0.0), math.radians(twist_deg)))
            twist_w = solve_swing_rbf_weights(drivers, twisted, radius_rad=0.6)
            for a, b in zip(base_w, twist_w):
                self.assertLess(abs(a - b), 1e-5)

        swing_part, twist_part = decompose_swing_twist(
            _quat_mul(query_swing, _quat_axis_angle((1.0, 0.0, 0.0), math.radians(75.0))),
            axis=(1.0, 0.0, 0.0),
        )
        recomposed = _quat_mul(swing_part, twist_part)
        self.assertLess(_quat_angle_rad(recomposed, _quat_mul(query_swing, _quat_axis_angle((1.0, 0.0, 0.0), math.radians(75.0)))), 1e-6)
        self.assertAlmostEqual(twist_part[1], 0.0, delta=1e-9)
        self.assertAlmostEqual(twist_part[2], 0.0, delta=1e-9)

        forearm_pronation_90 = _quat_mul(
            _quat_axis_angle((0.0, 0.0, 1.0), math.radians(30.0)),
            _quat_axis_angle((1.0, 0.0, 0.0), math.radians(90.0)),
        )
        twist_bone_name = "leftLowerArmTwist"
        self.assertEqual(CANONICAL_TWIST_BONE_PARENTS[twist_bone_name], "leftLowerArm")
        helper_q = drive_twist_swing_helper(
            forearm_pronation_90, twist_weight=0.5, swing_weight=0.0, axis=(1.0, 0.0, 0.0)
        )
        expected_45 = _quat_axis_angle((1.0, 0.0, 0.0), math.radians(45.0))
        self.assertLess(_quat_angle_rad(helper_q, expected_45), 1e-5)

        cancel_q = drive_twist_swing_helper(
            forearm_pronation_90, twist_weight=-1.0, swing_weight=-1.0, axis=(1.0, 0.0, 0.0)
        )
        self.assertLess(_quat_angle_rad(_quat_mul(forearm_pronation_90, cancel_q), (0.0, 0.0, 0.0, 1.0)), 1e-5)

    def test_two_bone_ik_foot_lock_and_mirror(self) -> None:
        hip = (0.09, 0.90, 0.0)
        knee = (0.09, 0.48, 0.02)
        ankle = (0.09, 0.06, 0.0)
        target = (0.09, 0.28, 0.24)
        res = solve_two_bone_limb_ik(hip, knee, ankle, target, pole_dir=(0.0, 0.0, 1.0))

        self.assertFalse(res["clamped"])
        self.assertLess(math.dist(res["end_pos"], target), 1e-4)
        u_orig = math.dist(hip, knee)
        l_orig = math.dist(knee, ankle)
        self.assertAlmostEqual(math.dist(res["root_pos"], res["mid_pos"]), u_orig, delta=1e-9)
        self.assertAlmostEqual(math.dist(res["mid_pos"], res["end_pos"]), l_orig, delta=1e-9)

        rot_upper = _quat_rotate(res["upper_rot"], (knee[0] - hip[0], knee[1] - hip[1], knee[2] - hip[2]))
        new_upper = (res["mid_pos"][0] - hip[0], res["mid_pos"][1] - hip[1], res["mid_pos"][2] - hip[2])
        self.assertLess(math.dist(rot_upper, new_upper), 1e-6)

        foot_lock = solve_foot_lock_lift(hip, knee, ankle, left_sole_y=0.012, right_sole_y=0.0)
        self.assertTrue(foot_lock["applied"])
        self.assertEqual(foot_lock["lift_side"], "right")
        self.assertAlmostEqual(foot_lock["lift_m"], 0.012, delta=1e-6)
        self.assertAlmostEqual(foot_lock["lifted_sole_y"], 0.012, delta=1e-6)
        self.assertLess(foot_lock["residual_gap_m"], 1e-6)
        self.assertAlmostEqual(math.dist(foot_lock["hip_pos"], foot_lock["knee_pos"]), u_orig, delta=1e-9)
        self.assertAlmostEqual(math.dist(foot_lock["knee_pos"], foot_lock["ankle_pos"]), l_orig, delta=1e-9)

        noop_lock = solve_foot_lock_lift(hip, knee, ankle, left_sole_y=0.0001, right_sole_y=0.0)
        self.assertFalse(noop_lock["applied"])

        q = _quat_axis_angle((0.3, -0.7, 0.65), math.radians(63.0))
        q_mir = mirror_quat_x(q)
        q_back = mirror_quat_x(q_mir)
        self.assertLess(_quat_angle_rad(q, q_back), 1e-12)
        v = (0.4, -0.2, 0.9)
        rv = _quat_rotate(q, v)
        rv_mir = _quat_rotate(q_mir, (-v[0], v[1], v[2]))
        self.assertLess(math.dist((-rv[0], rv[1], rv[2]), rv_mir), 1e-9)

    def test_repair_degenerate_tangents(self) -> None:
        normals = [
            (0.0, 0.0, 1.0),
            (0.05, 0.9987492, 0.0),
            (0.5773503, 0.5773503, 0.5773503),
            (0.0, 0.0, 1.0),
            (0.0, 1.0, 0.0),
        ]
        tangents = [
            (0.0, 0.0, 0.0, 1.0),
            (0.0, 0.0, 0.0, -1.0),
            (0.1, 0.0, 0.0, 1.0),
            (1.0, 0.0, 0.0, -1.0),
            (math.nan, 0.0, 0.0, 1.0),
        ]
        repaired = repair_degenerate_tangents(normals, tangents)
        self.assertEqual(len(repaired), len(normals))
        for n, t in zip(normals, repaired):
            norm_t = math.sqrt(t[0] ** 2 + t[1] ** 2 + t[2] ** 2)
            dot_nt = n[0] * t[0] + n[1] * t[1] + n[2] * t[2]
            self.assertAlmostEqual(norm_t, 1.0, delta=1e-6)
            self.assertLess(abs(dot_nt), 1e-6)
            self.assertIn(t[3], (-1.0, 1.0))
        self.assertEqual(repaired[0][3], 1.0)
        self.assertEqual(repaired[1][3], -1.0)
        self.assertEqual(repaired[3], (1.0, 0.0, 0.0, -1.0))


if __name__ == "__main__":
    unittest.main()
