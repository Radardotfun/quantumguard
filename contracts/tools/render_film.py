"""
Cinematic Gargantua-style blue black hole: near edge-on thin disk, smooth lensed halo,
no Doppler asymmetry (as in the film), bloom + anamorphic streak + grain + 2.39:1 bars.
Usage: python render_film.py <out_dir> <W> <H> <frames> <fps>
"""
import sys, os, time
from pathlib import Path
from multiprocessing import Pool
import numpy as np
from PIL import Image, ImageFilter
sys.path.insert(0, os.path.dirname(__file__))
import render_space as rs
import render_video as rv

F32 = np.float32
rs.RIN, rs.ROUT = 2.6, 16.0
CORE = np.array([0.92, 0.97, 1.00], F32)
BLUE = np.array([0.35, 0.62, 1.00], F32)
DEEP = np.array([0.10, 0.25, 0.85], F32)


def disk_film(p, r, raydir, t):
    omega = 1.0 / r ** 1.5
    a = -t * omega * 1.6
    ca, sa = np.cos(a), np.sin(a)
    qx = ca * p[:, 0] - sa * p[:, 1]
    qz = sa * p[:, 0] + ca * p[:, 1]
    streak = rs.fbm(r * 9.0 + qx * 0.08, qz * 0.08 + 3.0)          # fine concentric streaks
    clump = rs.fbm(qx * 0.35 + 1.0, qz * 0.35 - 2.0)                 # soft large-scale variation
    n = 0.65 * streak + 0.35 * clump
    tt = np.clip((r - rs.RIN) / (rs.ROUT - rs.RIN), 0, 1)
    c = rs.mix(CORE, BLUE, rs.smoothstep(0.0, 0.22, tt)[:, None])
    c = rs.mix(c, DEEP, rs.smoothstep(0.22, 1.0, tt)[:, None])
    inner = rs.smoothstep(rs.RIN, rs.RIN + 0.35, r)
    outer = rs.smoothstep(rs.ROUT, rs.ROUT - 7.0, r)
    falloff = (rs.RIN / r) ** 1.6
    bright = (0.55 + 0.9 * n) * falloff * 4.6
    alpha = np.clip((0.55 + 0.6 * n) * inner * outer, 0, 1)
    return c * bright[:, None], alpha


def shade(args):
    i, t, W, H, out, NF = args
    hit, hp, hr, hv, bg = rv.G['hit'], rv.G['hp'], rv.G['hr'], rv.G['hv'], rv.G['bg']
    col = np.zeros((W * H, 3), F32); trans = np.ones(W * H, F32)
    for k in range(rv.K):
        m = np.nonzero(hit[k])[0]
        if m.size == 0: continue
        rgb, a = disk_film(np.asarray(hp[k][m]), np.asarray(hr[k][m]), np.asarray(hv[k][m]), t)
        col[m] += trans[m][:, None] * rgb * a[:, None]; trans[m] *= 1 - a
    col += trans[:, None] * np.asarray(bg) * 0.9
    img = 1 - np.exp(-col.reshape(H, W, 3) * 1.0)
    img = np.clip(img, 0, 1) ** 0.95
    im = Image.fromarray((img * 255).astype(np.uint8))
    arr = np.asarray(im).astype(F32) / 255
    bright = np.clip(arr - 0.5, 0, 1) * 2
    bim = Image.fromarray((bright * 255).astype(np.uint8))
    b1 = np.asarray(bim.filter(ImageFilter.GaussianBlur(W / 160))).astype(F32) / 255
    b2 = np.asarray(bim.filter(ImageFilter.GaussianBlur(W / 40))).astype(F32) / 255
    # anamorphic streak: wide horizontal blur of the brightest parts, tinted blue
    hot = np.clip(arr - 0.8, 0, 1) * 5
    hs = Image.fromarray((np.clip(hot, 0, 1) * 255).astype(np.uint8)).resize((max(8, W // 16), H), Image.BILINEAR)
    hs = hs.filter(ImageFilter.GaussianBlur(3)).resize((W, H), Image.BILINEAR)
    streak = np.asarray(hs).astype(F32) / 255 * np.array([0.35, 0.6, 1.0], F32)
    out_img = np.clip(arr + b1 * 0.55 + b2 * 0.45 + streak * 0.35, 0, 1)
    yy, xx = np.mgrid[0:H, 0:W]
    vig = 1 - 0.35 * (((xx - W / 2) / W) ** 2 + ((yy - H / 2) / H) ** 2) * 2.2
    out_img *= vig[..., None]
    rng = np.random.default_rng(i)
    out_img += rng.normal(0, 0.018, (H, W, 1)).astype(F32)
    bar = int(H * (1 - (W / 2.39) / W * W / H) / 2) if W / H < 2.39 else 0
    o = (np.clip(out_img, 0, 1) * 255).astype(np.uint8)
    if bar > 0: o[:bar] = 0; o[H - bar:] = 0
    Image.fromarray(o).save(os.path.join(out, f'f{i:04d}.png'))
    return i


if __name__ == '__main__':
    out = sys.argv[1]; W, H, NF, FPS = (int(x) for x in sys.argv[2:6])
    Path(out).mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    cache = os.path.join(out, 'trace.npz')
    if not os.path.exists(cache):
        hit, hp, hr, hv, bg = rv.trace(W, H, dist=15.0, incl=1.535, yaw=0.9, shift=0.0, fov=0.95)
        np.savez(cache, hit=hit, hp=hp, hr=hr, hv=hv, bg=bg)
    print(f'trace ready {time.time() - t0:.0f}s', flush=True)
    jobs = [(i, 4.0 + i / FPS * 1.4, W, H, out, NF) for i in range(NF)]
    with Pool(max(2, (os.cpu_count() or 4) - 1), initializer=rv.init, initargs=(cache,)) as pool:
        for n, _ in enumerate(pool.imap_unordered(shade, jobs, chunksize=2), 1):
            if n % 48 == 0: print(f'  frames {n}/{NF}  {time.time() - t0:.0f}s', flush=True)
    print('done', round(time.time() - t0))
