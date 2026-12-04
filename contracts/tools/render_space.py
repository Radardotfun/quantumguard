"""
Offline renderer for QuantumGuard's space imagery (cosmic blue + cosmic purple).

  black hole : Schwarzschild ray tracing (a = -1.5 h^2 r / |r|^5, r_s = 1), thin accretion disk
               with relativistic beaming, lensed starfield and nebula behind it.
  nebula     : domain-warped fbm cloud plate for section backgrounds.

Usage:  python render_space.py <out_dir>
Writes: blackhole-wide.webp (1920x1080), blackhole-tall.webp (900x1600), nebula.webp (1920x1080)
"""
import sys, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

RIN, ROUT = 3.0, 13.5
F32 = np.float32


def fract(a):
    return a - np.floor(a)


def hash2(x, y):
    px = fract(x * 123.34)
    py = fract(y * 456.21)
    d = px * (px + 45.32) + py * (py + 45.32)
    px = px + d
    py = py + d
    return fract(px * py)


def noise(x, y):
    ix, iy = np.floor(x), np.floor(y)
    fx, fy = x - ix, y - iy
    ux, uy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a = hash2(ix, iy); b = hash2(ix + 1, iy); c = hash2(ix, iy + 1); d = hash2(ix + 1, iy + 1)
    return (a + (b - a) * ux) * (1 - uy) + (c + (d - c) * ux) * uy


def fbm(x, y, octaves=5):
    v = np.zeros_like(x); a = 0.5
    for _ in range(octaves):
        v += a * noise(x, y)
        x, y = 1.6 * x - 1.2 * y, 1.2 * x + 1.6 * y
        a *= 0.5
    return v


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    return a + (b - a) * t


# ---------------------------------------------------------------- palette
HOT = np.array([0.86, 0.92, 1.00], F32) * 3.0     # blue-white inner edge
MID = np.array([0.26, 0.48, 1.00], F32) * 1.9     # cosmic blue
COOL = np.array([0.58, 0.22, 1.00], F32) * 1.05   # cosmic purple
DEEP = np.array([0.30, 0.08, 0.55], F32) * 0.6   # outer violet


def background(d):
    """Lensed sky: violet/blue nebula + stars, from ray direction d (N,3)."""
    th = np.arctan2(d[:, 2], d[:, 0])
    ph = np.arcsin(np.clip(d[:, 1], -1, 1))
    n = fbm(th * 1.5 + 2.0, ph * 1.5 + 7.0)
    m = fbm(th * 3.1 - 5.0, ph * 3.1 - 1.0)
    w = fbm(th * 0.8 + 11.0, ph * 0.8 + 3.0)
    neb = mix(np.array([0.05, 0.03, 0.16], F32), np.array([0.34, 0.12, 0.62], F32), m[:, None])
    neb = neb * smoothstep(0.40, 0.95, n)[:, None]
    neb += np.array([0.04, 0.14, 0.36], F32) * (smoothstep(0.50, 1.0, w) * 0.9)[:, None]
    # stars on a fine grid in sky coordinates
    sx, sy = th * 160.0, ph * 160.0
    ix, iy = np.floor(sx), np.floor(sy)
    fx, fy = sx - ix - 0.5, sy - iy - 0.5
    h = hash2(ix, iy)
    ox, oy = hash2(ix + 3.1, iy + 3.1) - 0.5, hash2(ix + 7.7, iy + 7.7) - 0.5
    dd = np.sqrt((fx - ox * 0.6) ** 2 + (fy - oy * 0.6) ** 2)
    star = np.where(h > 0.975, smoothstep(0.22, 0.0, dd) * (h - 0.975) * 60.0, 0.0)
    warm = hash2(ix + 1.7, iy + 1.7)
    scol = mix(np.array([0.70, 0.80, 1.00], F32), np.array([0.90, 0.80, 1.00], F32), warm[:, None])
    return neb * 0.65 + star[:, None] * scol


def disk(p, r, raydir, t=9.0):
    omega = 1.0 / r ** 1.5
    a = -t * omega * 2.2
    ca, sa = np.cos(a), np.sin(a)
    qx = ca * p[:, 0] - sa * p[:, 2]
    qz = sa * p[:, 0] + ca * p[:, 2]
    n = fbm(qx * 0.9, qz * 0.9) * 0.5 + fbm(r * 5.5 + qx * 0.22, qz * 0.22) * 0.5
    tt = np.clip((r - RIN) / (ROUT - RIN), 0, 1)
    c = mix(HOT, MID, smoothstep(0.0, 0.28, tt)[:, None])
    c = mix(c, COOL, smoothstep(0.28, 0.75, tt)[:, None])
    c = mix(c, DEEP, smoothstep(0.75, 1.0, tt)[:, None])
    edge = smoothstep(RIN, RIN + 0.45, r) * smoothstep(ROUT, ROUT - 4.5, r)
    vx, vz = -p[:, 2], p[:, 0]
    vn = np.sqrt(vx * vx + vz * vz) + 1e-9
    beta = np.sqrt(0.5 / r)
    cos_t = -(vx * raydir[:, 0] + vz * raydir[:, 2]) / vn
    D = np.sqrt(1 - beta * beta) / (1 - beta * cos_t)
    boost = np.clip(D ** 3, 0.12, 6.0)
    # approaching side shifts blue-white, receding side purple
    tint = mix(np.array([1.10, 0.62, 1.15], F32), np.array([0.85, 1.00, 1.25], F32), smoothstep(0.75, 1.35, D)[:, None])
    alpha = np.clip((0.32 + n) * edge * 1.15, 0, 1)
    rgb = c * tint * ((0.45 + n * 1.15) * boost)[:, None]
    return rgb, alpha


def render_blackhole(W, H, dist, incl, yaw, shift, fov=0.9, steps=320, batch=350_000):
    t0 = time.time()
    ys, xs = np.mgrid[0:H, 0:W]
    ux = ((xs + 0.5) - 0.5 * W) / H
    uy = ((H - ys - 0.5) - 0.5 * H) / H - shift
    ux, uy = ux.ravel().astype(F32), uy.ravel().astype(F32)
    cam = dist * np.array([np.sin(incl) * np.cos(yaw), np.cos(incl), np.sin(incl) * np.sin(yaw)], F32)
    fw = -cam / np.linalg.norm(cam)
    rt = np.cross(fw, [0, 1, 0]); rt /= np.linalg.norm(rt)
    up = np.cross(rt, fw)
    out = np.zeros((W * H, 3), F32)
    for s in range(0, W * H, batch):
        bx, by = ux[s:s + batch], uy[s:s + batch]
        n = bx.size
        d = fw[None, :] + (bx[:, None] * rt[None, :] + by[:, None] * up[None, :]) * fov
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        P = np.repeat(cam[None, :], n, axis=0).astype(F32)
        V = d.astype(F32)
        H2 = np.sum(np.cross(P, V) ** 2, axis=1)
        col = np.zeros((n, 3), F32); trans = np.ones(n, F32)
        captured = np.zeros(n, bool); fvel = np.zeros((n, 3), F32)
        act = np.arange(n)
        for _ in range(steps):
            if act.size == 0:
                break
            r = np.linalg.norm(P, axis=1)
            dt = np.clip(0.05 * r, 0.02, 1.2)
            acc = -1.5 * H2[:, None] * P / (r ** 5)[:, None]
            NP = P + V * dt[:, None]
            NV = V + acc * dt[:, None]
            cr = P[:, 1] * NP[:, 1] < 0
            if cr.any():
                ci = np.nonzero(cr)[0]
                tt = P[ci, 1] / (P[ci, 1] - NP[ci, 1])
                hp = P[ci] + (NP[ci] - P[ci]) * tt[:, None]
                hr = np.sqrt(hp[:, 0] ** 2 + hp[:, 2] ** 2)
                ok = (hr > RIN) & (hr < ROUT)
                if ok.any():
                    ci, hp, hr = ci[ok], hp[ok], hr[ok]
                    vd = V[ci] / np.linalg.norm(V[ci], axis=1, keepdims=True)
                    rgb, a = disk(hp, hr, vd)
                    g = act[ci]
                    col[g] += trans[g][:, None] * rgb * a[:, None]
                    trans[g] *= 1 - a
            P, V = NP, NV
            nr = np.linalg.norm(P, axis=1)
            cap = nr < 1.0
            done = cap | (nr > 90) | (trans[act] < 0.02)
            captured[act[cap]] = True
            fvel[act[done]] = V[done]
            keep = ~done
            act, P, V, H2 = act[keep], P[keep], V[keep], H2[keep]
        fvel[act] = V
        esc = ~captured
        if esc.any():
            vd = fvel[esc] / np.linalg.norm(fvel[esc], axis=1, keepdims=True)
            col[esc] += trans[esc][:, None] * background(vd)
        out[s:s + n] = col
        print(f"  rows {s // W}/{H}  {time.time() - t0:.0f}s", flush=True)
    img = out.reshape(H, W, 3)
    return img


def tonemap(img, exposure=1.1):
    img = 1 - np.exp(-img * exposure)
    h, w = img.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    u = (xx - w / 2) / h; v = (yy - h / 2) / h
    img *= (1 - 0.22 * (u * u + v * v))[..., None]
    return np.clip(img, 0, 1) ** 0.92


def bloom(im, radius, strength):
    arr = np.asarray(im).astype(F32) / 255
    bright = np.clip(arr - 0.55, 0, 1) / 0.45
    b = Image.fromarray((bright * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius))
    out = np.clip(arr + np.asarray(b).astype(F32) / 255 * strength, 0, 1)
    return Image.fromarray((out * 255).astype(np.uint8))


def save(img, path, size):
    im = Image.fromarray((img * 255).astype(np.uint8))
    im = im.resize(size, Image.LANCZOS)
    im = bloom(im, radius=max(6, size[0] // 90), strength=0.55)
    im.save(path, 'WEBP', quality=84, method=6)
    print('wrote', path, Path(path).stat().st_size // 1024, 'KB')


def render_nebula(W, H):
    ys, xs = np.mgrid[0:H, 0:W].astype(F32)
    u = (xs - 0.5 * W) / H * 1.55 + 3.1
    v = (ys - 0.5 * H) / H * 1.55 + 1.1
    qx, qy = fbm(u, v), fbm(u + 5.2, v + 1.3)
    rx, ry = fbm(u + 3 * qx + 1.7, v + 3 * qy + 9.2), fbm(u + 3 * qx + 8.3, v + 3 * qy + 2.8)
    n = fbm(u + 2.4 * rx, v + 2.4 * ry, 6)
    dens = smoothstep(0.28, 0.95, n)
    c1 = np.array([0.05, 0.06, 0.28], F32); c2 = np.array([0.45, 0.16, 0.78], F32); c3 = np.array([0.35, 0.62, 1.0], F32)
    col = mix(c1, c2, np.clip(np.sqrt(qx * qx + qy * qy) * 0.9, 0, 1)[..., None])
    col = mix(col, c3, np.clip(rx * rx * 1.3, 0, 1)[..., None])
    fxd, fyd = (xs - 0.62 * W) / H, (ys - 0.4 * H) / H
    focus = np.exp(-(fxd ** 2 + fyd ** 2) * 1.6)
    neb = col * (dens * (0.30 + 1.2 * focus))[..., None]
    dust = smoothstep(0.48, 0.82, fbm(u * 1.9 - rx + 11.0, v * 1.9 - ry + 11.0))
    neb *= (1 - 0.6 * dust)[..., None]
    neb += c3 * (focus ** 4 * 0.3 * n)[..., None]
    img = np.array([0.012, 0.014, 0.035], F32) + neb
    # stars
    rng = np.random.default_rng(7)
    k = int(W * H / 1800)
    sx, sy = rng.integers(0, W, k), rng.integers(0, H, k)
    br = rng.random(k) ** 3
    img[sy, sx] += (0.4 + 1.6 * br)[:, None] * np.array([0.85, 0.9, 1.0], F32)
    return np.clip(1 - np.exp(-img * 1.25), 0, 1) ** 0.92


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1 else '.')
    out.mkdir(parents=True, exist_ok=True)
    print('black hole, wide')
    wide = render_blackhole(2400, 1350, dist=24.0, incl=1.42, yaw=0.9, shift=0.10)
    save(tonemap(wide), out / 'blackhole-wide.webp', (1920, 1080))
    print('black hole, tall')
    tall = render_blackhole(1080, 1920, dist=30.0, incl=1.42, yaw=0.9, shift=0.17, fov=0.95)
    save(tonemap(tall), out / 'blackhole-tall.webp', (900, 1600))
    print('nebula')
    neb = render_nebula(1920, 1080)
    im = Image.fromarray((neb * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6))
    im.save(out / 'nebula.webp', 'WEBP', quality=82, method=6)
    print('wrote nebula.webp', (out / 'nebula.webp').stat().st_size // 1024, 'KB')


if __name__ == '__main__':
    main()
