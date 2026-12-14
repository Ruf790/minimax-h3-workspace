"""Small ffmpeg & frame-selection work on the animations of «2D Game Animation»: a slower motion video, a movement that ends where it began,
smart keyframe selection, and rebuilding sprite sheets / WEBP from chosen frames."""
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _run(ff, *args):
    p = subprocess.run([ff, "-hide_banner", "-y", *args], capture_output=True, creationflags=NOWIN)
    log = p.stderr.decode("utf-8", "ignore")
    if p.returncode != 0:
        raise RuntimeError(log[-200:].strip())
    return log


def slow_video(ff, content, suffix, times, folder):
    """The same video played `times` times slower, 24 frames a second, without sound (the model only needs the movements)."""
    src, out = Path(folder) / f"in{suffix}", Path(folder) / "slow.mp4"
    src.write_bytes(content)
    # frames are repeated, not blended: blending leaves «ghost» limbs and cuts off the end of the clip (the landing of a jump)
    _run(ff, "-v", "error", "-i", str(src), "-an", "-vf", f"setpts={times}*PTS,fps=24,scale=trunc(iw/2)*2:trunc(ih/2)*2",
         "-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", str(out))
    return out.read_bytes()


def _box(ff, path, crop=""):
    """(x0, y0, x1, y1) of everything that is not transparent, or None."""
    log = _run(ff, "-i", str(path), "-vf", "format=rgba,alphaextract," + crop + "bbox=min_val=128", "-f", "null", "-")
    m = re.search(r"x1:(\d+) x2:(\d+) y1:(\d+) y2:(\d+)", log)
    return (int(m[1]), int(m[3]), int(m[2]) + 1, int(m[4]) + 1) if m else None


def _stand(ff, path):
    """Where the figure stands: the middle between the feet, the ground line, the height of the figure."""
    box = _box(ff, path)
    if not box:
        return None
    x0, y0, x1, y1 = box
    strip = max(2, round((y1 - y0) * 0.08))
    feet = _box(ff, path, f"crop=iw:{strip}:0:{y1 - strip},")
    return ((feet[0] + feet[2]) / 2 if feet else (x0 + x1) / 2), y1, y1 - y0


def same_place(ff, frames, size):
    """Brings the end of a movement back to the place and size of its beginning. The correction grows smoothly through the middle
    of the movement (the jump itself), the first frames are not touched. `frames`: the PNG files in order, changed in place.
    False: nothing to correct or the figure was not found."""
    width, height = size
    if len(frames) < 3 or not width or not height:
        return False
    first, last = _stand(ff, frames[0]), _stand(ff, frames[-1])
    if not first or not last:
        return False
    (ax, ay, ah), (bx, by, bh) = first, last
    scale = min(1.35, max(0.75, ah / bh))
    if abs(ax - bx) < 3 and abs(ay - by) < 3 and abs(scale - 1) < 0.02:
        return False
    start, end = int(len(frames) * 0.28), max(int(len(frames) * 0.82), int(len(frames) * 0.28) + 1)
    for i, frame in enumerate(frames):
        t = min(1.0, max(0.0, (i - start) / (end - start)))
        w = t * t * (3 - 2 * t)
        if not w:
            continue
        s = 1 + (scale - 1) * w
        sw, sh = round(width * s), round(height * s)
        # the last frame's feet point moves towards the first one's
        x = round(bx + w * (ax - bx) - s * bx)
        y = round(by + w * (ay - by) - s * by)
        big_w, big_h = width * 4, height * 4
        out = frame.with_name(frame.stem + ".tmp.png")
        _run(ff, "-v", "error", "-i", str(frame), "-vf",
             f"format=gbrap,premultiply=inplace=1,scale={sw}:{sh}:flags=bicubic,format=gbrap,unpremultiply=inplace=1,format=rgba,"
             f"pad={big_w}:{big_h}:{width + x}:{height + y}:color=black@0,crop={width}:{height}:{width}:{height},format=rgba",
             "-frames:v", "1", str(out))
        out.replace(frame)
    return True


def smart_select_indices(frame_paths, count=0, loop=True):
    """Selects visually important frames (key poses, motion peaks, silhouette changes) while skipping near-duplicate static frames.
    Returns sorted 0-based indices. Falls back to uniform selection if cv2/numpy is unavailable."""
    total = len(frame_paths)
    if total <= 2 or (count and count >= total):
        return list(range(total))
    try:
        import cv2
        import numpy as np
    except Exception:
        if count and count > 0:
            if loop or count == 1:
                return [i * total // count for i in range(count)]
            return [round(i * (total - 1) / (count - 1)) for i in range(count)]
        return list(range(total))

    vecs = []
    for p in frame_paths:
        data = np.fromfile(str(p), dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_UNCHANGED)
        if img is None:
            vecs.append(np.zeros((96, 96, 4), dtype=np.float32).ravel())
            continue
        small = cv2.resize(img, (96, 96), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
        if small.ndim == 2:
            small = np.repeat(small[:, :, None], 3, axis=2)
        if small.shape[2] == 4:
            alpha = small[:, :, 3:4]
            rgb = small[:, :, :3] * alpha
            # weight alpha silhouette higher so pose/angle changes dominate over tiny shading flicker
            feat = np.concatenate([rgb, alpha * 1.6], axis=2)
        else:
            feat = small[:, :, :3]
        vecs.append(feat.ravel())

    feats = np.stack(vecs, axis=0)
    # Pairwise consecutive difference & pose-reversal (curvature) score
    diffs = np.linalg.norm(feats[1:] - feats[:-1], axis=1)
    max_step = float(np.max(diffs)) if len(diffs) else 0.0
    if max_step < 1e-6:
        # Completely static animation
        k = max(1, min(total, count)) if count > 0 else 1
        return [0] if k == 1 else [round(i * (total - 1) / (k - 1)) for i in range(k)]

    turn = np.zeros(total, dtype=np.float32)
    for i in range(1, total - 1):
        v1 = feats[i] - feats[i - 1]
        v2 = feats[i + 1] - feats[i]
        turn[i] = float(np.linalg.norm(v1 - v2))
    max_turn = float(np.max(turn)) or 1.0
    norm_turn = turn / max_turn

    if not count or count <= 0:
        # Automatic mode without fixed count: drop near-duplicate frames, keep significant pose changes & peaks
        # Threshold is relative to typical motion so subtle animations aren't wiped out
        nz = diffs[diffs > 1e-5]
        med = float(np.median(nz)) if len(nz) else max_step
        thresh = max(med * 0.85, max_step * 0.18)
        chosen = [0]
        last = 0
        for i in range(1, total):
            d = float(np.linalg.norm(feats[i] - feats[last]))
            is_peak = (0 < i < total - 1) and (norm_turn[i] > 0.45) and (d >= thresh * 0.55)
            if d >= thresh or is_peak:
                chosen.append(i)
                last = i
        if not loop and chosen[-1] != total - 1:
            if float(np.linalg.norm(feats[total - 1] - feats[chosen[-1]])) >= thresh * 0.35:
                chosen.append(total - 1)
        if len(chosen) < min(total, 2):
            chosen = [0, total - 1] if total > 1 else [0]
        return chosen

    # Target count specified: greedy farthest-point sampling in pose space with curvature bonus
    chosen = [0]
    if not loop and count >= 2:
        chosen.append(total - 1)
    chosen_set = set(chosen)
    min_dist = np.linalg.norm(feats - feats[0], axis=1)
    if not loop and count >= 2:
        min_dist = np.minimum(min_dist, np.linalg.norm(feats - feats[total - 1], axis=1))

    while len(chosen) < count:
        scores = min_dist * (1.0 + 0.45 * norm_turn)
        for c in chosen_set:
            scores[c] = -1.0
        best = int(np.argmax(scores))
        if scores[best] <= 0:
            # All remaining frames are identical to chosen ones: fill evenly from remaining
            for i in range(total):
                if i not in chosen_set:
                    chosen.append(i)
                    chosen_set.add(i)
                    if len(chosen) >= count:
                        break
            break
        chosen.append(best)
        chosen_set.add(best)
        d_new = np.linalg.norm(feats - feats[best], axis=1)
        min_dist = np.minimum(min_dist, d_new)

    return sorted(chosen)


def _stage_frames(frame_paths, tmp_dir):
    """Copies selected frames into a temp dir as 0001.png..NNNN.png for ffmpeg."""
    tmp = Path(tmp_dir)
    for idx, src in enumerate(frame_paths, 1):
        shutil.copyfile(src, tmp / f"{idx:04d}.png")
    return tmp / "%04d.png"


def build_sprite_from_list(ff, frame_paths, sheet_path, sw=0, sh=0, cols=0):
    """Assembles a PNG sprite sheet from an explicit ordered list of PNG frame paths."""
    sel = len(frame_paths)
    if not sel:
        raise ValueError("Не выбрано ни одного кадра")
    cols = max(1, min(int(cols or 0) or math.ceil(math.sqrt(sel)), sel))
    rows = math.ceil(sel / cols)
    with tempfile.TemporaryDirectory() as td:
        pattern = _stage_frames(frame_paths, td)
        vf = (f"scale={sw}:{sh}:flags=lanczos," if sw and sh else "") + f"tile={cols}x{rows}:margin=0:padding=0:color=0x00000000,format=rgba"
        _run(ff, "-v", "error", "-framerate", "24", "-i", str(pattern),
             "-vf", vf, "-frames:v", "1", "-fps_mode", "passthrough", str(sheet_path))
    return cols, rows


def build_webp_from_list(ff, frame_paths, webp_path, fps=12.0, sw=0, sh=0):
    """Assembles an animated lossless WEBP from an explicit ordered list of PNG frame paths."""
    if not frame_paths:
        raise ValueError("Не выбрано ни одного кадра")
    fps = max(1.0, min(60.0, float(fps or 12.0)))
    with tempfile.TemporaryDirectory() as td:
        pattern = _stage_frames(frame_paths, td)
        vf = (f"scale={sw}:{sh}:flags=lanczos," if sw and sh else "") + "format=bgra"
        _run(ff, "-v", "error", "-framerate", f"{fps:.4f}", "-i", str(pattern),
             "-vf", vf, "-c:v", "libwebp_anim", "-lossless", "1", "-loop", "0", str(webp_path))
