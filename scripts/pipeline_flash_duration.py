from __future__ import annotations


def _check_extended_flashing(
    transitions: list[int],
    total_frames: int,
    fps: float,
    *,
    extended_duration_s: float = 5.0,
    extended_min_hz: float = 2.0,
) -> tuple[bool, float, float, int | None]:
    # WHY(spec): ITU-R BT.1702-3 extended flashing: sustained >= 2 Hz flashing lasting >= 5.0 s fails.
    if len(transitions) < 4 or fps <= 0:
        return False, 0.0, 0.0, None
    max_gap_frames = 0.60 * fps
    best_dur = 0.0
    best_hz = 0.0
    worst_start: int | None = None
    hit = False
    hit_dur = 0.0
    hit_hz = 0.0
    hit_start: int | None = None

    runs: list[list[int]] = []
    cur_run: list[int] = [transitions[0]]
    for t in transitions[1:]:
        if t - cur_run[-1] > max_gap_frames:
            runs.append(cur_run)
            cur_run = [t]
        else:
            cur_run.append(t)
    runs.append(cur_run)

    for run in runs:
        rlen = len(run)
        if rlen < 4:
            continue
        for i in range(rlen - 3):
            for j in range(rlen - 1, i + 2, -1):
                span = run[j] - run[i]
                if span <= 0:
                    continue
                avg_step = span / float(j - i)
                hz = fps / (2.0 * avg_step)
                if hz < extended_min_hz - 1e-6:
                    continue
                eff_start = 0.0 if (i == 0 and run[0] <= avg_step + 1.0) else float(run[i])
                eff_end = (
                    float(total_frames)
                    if (j == rlen - 1 and (total_frames - run[j]) <= avg_step + 1.0)
                    else min(float(total_frames), float(run[j]) + avg_step)
                )
                dur_s = (eff_end - eff_start) / fps
                if dur_s > best_dur:
                    best_dur = dur_s
                    best_hz = hz
                    worst_start = run[i]
                if dur_s >= extended_duration_s - 1e-6 and dur_s > hit_dur:
                    hit = True
                    hit_dur = dur_s
                    hit_hz = hz
                    hit_start = run[i]
                break
    if hit:
        return True, round(hit_dur, 2), round(hit_hz, 2), hit_start
    return False, round(best_dur, 2), round(best_hz, 2), worst_start
