"""Small ffmpeg work on the animations of «2D Game Animation»: a slower motion video, and a movement that ends where it began."""
import re
import subprocess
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
