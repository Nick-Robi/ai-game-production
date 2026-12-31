from __future__ import annotations


def _simulate_jump_apex(
    jump_velocity: float,
    gravity: float,
    *,
    render_hz: int,
    fixed_tick_hz: int,
    fixed_timestep: bool,
) -> float:
    max_time_s = max(2.0, (2.5 * jump_velocity) / max(1e-6, abs(gravity)))
    frame_dt = 1.0 / float(render_hz)
    fixed_dt = 1.0 / float(fixed_tick_hz)
    y = 0.0
    v = jump_velocity
    max_y = 0.0
    elapsed = 0.0

    if fixed_timestep:
        acc = 0.0
        while elapsed < max_time_s:
            elapsed += frame_dt
            acc += frame_dt
            while acc >= fixed_dt - 1e-12:
                y += v * fixed_dt + 0.5 * gravity * fixed_dt * fixed_dt
                v += gravity * fixed_dt
                if y > max_y:
                    max_y = y
                acc -= fixed_dt
                if y <= 0.0 and v < 0.0:
                    return max_y
    else:
        while elapsed < max_time_s:
            elapsed += frame_dt
            v += gravity * frame_dt
            y += v * frame_dt
            if y > max_y:
                max_y = y
            if y <= 0.0 and v < 0.0:
                return max_y
    return max_y
