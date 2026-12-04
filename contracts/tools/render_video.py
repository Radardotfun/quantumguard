"""
Animated blue black hole (Interstellar style) for the QuantumGuard launch video.
Light paths are ray traced once (static camera); each frame re-shades the spinning,
differentially rotating accretion disk at the stored lensed crossings.

Usage: python render_video.py <frames_dir> [width height frames fps]
"""
import sys, os, time
from pathlib import Path
from multiprocessing import Pool
import numpy as np
from PIL import Image, ImageFilter
sys.path.insert(0, os.path.dirname(__file__))
import render_space as rs

F32 = np.float32
# all-blue palette
rs.HOT = np.array([0.88, 0.94, 1.00], F32) * 3.2
rs.MID = np.array([0.30, 0.55, 1.00], F32) * 2.0
rs.COOL = np.array([0.16, 0.32, 1.00], F32) * 1.1
rs.DEEP = np.array([0.06, 0.14, 0.50], F32) * 0.7
K = 4  # max disk crossings stored per ray


def disk_blue(p, r, raydir, t):
    omega = 1.0 / r ** 1.5
    a = -t * omega * 2.2
    ca, sa = np.cos(a), np.sin(a)
    qx = ca * p[:, 0] - sa * p[:, 1]
    qz = sa * p[:, 0] + ca * p[:, 1]
    n = rs.fbm(qx * 0.9, qz * 0.9) * 0.5 + rs.fbm(r * 5.5 + qx * 0.22, qz * 0.22) * 0.5
    tt = np.clip((r - rs.RIN) / (rs.ROUT - rs.RIN), 0, 1)
    c = rs.mix(rs.HOT, rs.MID, rs.smoothstep(0.0, 0.28, tt)[:, None])
    c = rs.mix(c, rs.COOL, rs.smoothstep(0.28, 0.75, tt)[:, None])
    c = rs.mix(c, rs.DEEP, rs.smoothstep(0.75, 1.0, tt)[:, None])
    edge = rs.smoothstep(rs.RIN, rs.RIN + 0.45, r) * rs.smoothstep(rs.ROUT, rs.ROUT - 4.5, r)
    vx, vz = -p[:, 1], p[:, 0]
    vn = np.sqrt(vx * vx + vz * vz) + 1e-9
    beta = np.sqrt(0.5 / r)
    cos_t = -(vx * raydir[:, 0] + vz * raydir[:, 2]) / vn
    D = np.sqrt(1 - beta * beta) / (1 - beta * cos_t)
    boost = np.clip(D ** 3, 0.12, 6.0)
    tint = rs.mix(np.array([0.75, 0.85, 1.15], F32), np.array([0.95, 1.00, 1.20], F32), rs.smoothstep(0.75, 1.35, D)[:, None])
    alpha = np.clip((0.32 + n) * edge * 1.15, 0, 1)
    return c * tint * ((0.45 + n * 1.15) * boost)[:, None], alpha


def background_blue(d):
    th = np.arctan2(d[:, 2], d[:, 0]); ph = np.arcsin(np.clip(d[:, 1], -1, 1))
    n = rs.fbm(th * 1.5 + 2.0, ph * 1.5 + 7.0); m = rs.fbm(th * 3.1 - 5.0, ph * 3.1 - 1.0)
    neb = rs.mix(np.array([0.02, 0.04, 0.14], F32), np.array([0.08, 0.20, 0.55], F32), m[:, None]) * rs.smoothstep(0.42, 0.95, n)[:, None]
    sx, sy = th * 160.0, ph * 160.0; ix, iy = np.floor(sx), np.floor(sy)
    fx, fy = sx - ix - 0.5, sy - iy - 0.5; h = rs.hash2(ix, iy)
    ox, oy = rs.hash2(ix + 3.1, iy + 3.1) - 0.5, rs.hash2(ix + 7.7, iy + 7.7) - 0.5
    dd = np.sqrt((fx - ox * 0.6) ** 2 + (fy - oy * 0.6) ** 2)
    star = np.where(h > 0.975, rs.smoothstep(0.22, 0.0, dd) * (h - 0.975) * 60.0, 0.0)
    return neb * 0.6 + star[:, None] * np.array([0.78, 0.86, 1.0], F32)


def trace(W, H, dist=19.0, incl=1.47, yaw=0.9, shift=0.04, fov=0.9, steps=340, batch=300_000):
    ys, xs = np.mgrid[0:H, 0:W]
    ux = (((xs + 0.5) - 0.5 * W) / H).ravel().astype(F32)
    uy = ((((H - ys - 0.5) - 0.5 * H) / H) - shift).ravel().astype(F32)
    cam = dist * np.array([np.sin(incl) * np.cos(yaw), np.cos(incl), np.sin(incl) * np.sin(yaw)], F32)
    fw = -cam / np.linalg.norm(cam); rt = np.cross(fw, [0, 1, 0]); rt /= np.linalg.norm(rt); up = np.cross(rt, fw)
    N = W * H
    hit = np.zeros((K, N), bool); hp = np.zeros((K, N, 2), F32); hr = np.zeros((K, N), F32); hv = np.zeros((K, N, 3), F32)
    bg = np.zeros((N, 3), F32)
    for s in range(0, N, batch):
        bx, by = ux[s:s + batch], uy[s:s + batch]; n = bx.size
        d = fw[None, :] + (bx[:, None] * rt[None, :] + by[:, None] * up[None, :]) * fov
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        P = np.repeat(cam[None, :], n, axis=0).astype(F32); V = d.astype(F32)
        H2 = np.sum(np.cross(P, V) ** 2, axis=1)
        cnt = np.zeros(n, np.int8); captured = np.zeros(n, bool); fvel = np.zeros((n, 3), F32); act = np.arange(n)
        for _ in range(steps):
            if act.size == 0: break
            r = np.linalg.norm(P, axis=1); dt = np.clip(0.05 * r, 0.02, 1.2)
            NP = P + V * dt[:, None]; NV = V + (-1.5 * H2[:, None] * P / (r ** 5)[:, None]) * dt[:, None]
            cr = np.nonzero(P[:, 1] * NP[:, 1] < 0)[0]
            if cr.size:
                tt = P[cr, 1] / (P[cr, 1] - NP[cr, 1]); q = P[cr] + (NP[cr] - P[cr]) * tt[:, None]
                rr = np.sqrt(q[:, 0] ** 2 + q[:, 2] ** 2); ok = (rr > rs.RIN) & (rr < rs.ROUT)
                cr, q, rr = cr[ok], q[ok], rr[ok]
                g = act[cr]; slot = cnt[g]; keep = slot < K
                g, cr, q, rr, slot = g[keep], cr[keep], q[keep], rr[keep], slot[keep]
                gi = g + s
                hit[slot, gi] = True; hp[slot, gi, 0] = q[:, 0]; hp[slot, gi, 1] = q[:, 2]; hr[slot, gi] = rr
                hv[slot, gi] = V[cr] / np.linalg.norm(V[cr], axis=1, keepdims=True)
                cnt[g] += 1
            P, V = NP, NV
            nr = np.linalg.norm(P, axis=1); cap = nr < 1.0; done = cap | (nr > 90)
            captured[act[cap]] = True; fvel[act[done]] = V[done]
            act, P, V, H2 = act[~done], P[~done], V[~done], H2[~done]
        fvel[act] = V
        e = ~captured
        b = np.zeros((n, 3), F32)
        b[e] = background_blue(fvel[e] / np.linalg.norm(fvel[e], axis=1, keepdims=True))
        bg[s:s + n] = b
        print(f'  traced {min(s + batch, N)}/{N}', flush=True)
    return hit, hp, hr, hv, bg


G = {}
def init(path):
    z = np.load(path, mmap_mode='r'); G.update({k: z[k] for k in z.files})

def shade(args):
    i, t, W, H, out = args
    hit, hp, hr, hv, bg = G['hit'], G['hp'], G['hr'], G['hv'], G['bg']
    col = np.zeros((W * H, 3), F32); trans = np.ones(W * H, F32)
    for k in range(K):
        m = np.nonzero(hit[k])[0]
        if m.size == 0: continue
        rgb, a = disk_blue(np.asarray(hp[k][m]), np.asarray(hr[k][m]), np.asarray(hv[k][m]), t)
        col[m] += trans[m][:, None] * rgb * a[:, None]; trans[m] *= 1 - a
    col += trans[:, None] * np.asarray(bg)
    img = rs.tonemap(col.reshape(H, W, 3))
    im = Image.fromarray((img * 255).astype(np.uint8))
    im = rs.bloom(im, radius=max(6, W // 90), strength=0.6)
    im.save(os.path.join(out, f'f{i:04d}.png'))
    return i


if __name__ == '__main__':
    out = sys.argv[1]; W, H, NF, FPS = (int(x) for x in (sys.argv[2:6] if len(sys.argv) > 5 else (1920, 1080, 312, 24)))
    Path(out).mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    cache = os.path.join(out, 'trace.npz')
    if not os.path.exists(cache):
        hit, hp, hr, hv, bg = trace(W, H)
        np.savez(cache, hit=hit, hp=hp, hr=hr, hv=hv, bg=bg)
    print(f'trace ready {time.time() - t0:.0f}s', flush=True)
    jobs = [(i, 6.0 + i / FPS * 1.7, W, H, out) for i in range(NF)]
    with Pool(max(2, (os.cpu_count() or 4) - 1), initializer=init, initargs=(cache,)) as pool:
        for n, _ in enumerate(pool.imap_unordered(shade, jobs, chunksize=2), 1):
            if n % 24 == 0: print(f'  frames {n}/{NF}  {time.time() - t0:.0f}s', flush=True)
    print('done', time.time() - t0)
