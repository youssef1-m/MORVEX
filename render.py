"""Tiny numpy rasterizer: renders a triangle mesh to RGB + mask + depth.

Used for previews and for measuring geometry/colour fidelity against the input photo.
Camera convention matches TripoSR's canonical frame: object at origin, +Y up,
azimuth 0 = camera on +Z, looking at the origin.
"""
import numpy as np


def camera_eye(azimuth_deg, elevation_deg, radius):
    """TripoSR convention: world is Z-up, azimuth 0 puts the camera on +X."""
    a = np.radians(azimuth_deg)
    e = np.radians(elevation_deg)
    return np.array([radius * np.cos(e) * np.cos(a),
                     radius * np.cos(e) * np.sin(a),
                     radius * np.sin(e)], dtype=np.float64)


def view_matrix(eye, target=(0.0, 0.0, 0.0), up=(0.0, 0.0, 1.0)):
    eye = np.asarray(eye, float)
    tgt = np.asarray(target, float)
    f = tgt - eye
    f = f / (np.linalg.norm(f) + 1e-12)
    s = np.cross(f, np.asarray(up, float))
    s = s / (np.linalg.norm(s) + 1e-12)
    u = np.cross(s, f)
    R = np.stack([s, u, -f], 0)
    return R, eye


def sample_texture(tex, u, v):
    """Bilinear sample of an HxWx3 texture at uv in 0..1 (v flipped)."""
    h, w = tex.shape[:2]
    x = np.clip(u, 0, 1) * (w - 1)
    y = np.clip(1.0 - v, 0, 1) * (h - 1)
    x0 = np.floor(x).astype(int); y0 = np.floor(y).astype(int)
    x1 = np.clip(x0 + 1, 0, w - 1); y1 = np.clip(y0 + 1, 0, h - 1)
    fx = (x - x0)[..., None]; fy = (y - y0)[..., None]
    t00 = tex[y0, x0]; t10 = tex[y0, x1]; t01 = tex[y1, x0]; t11 = tex[y1, x1]
    top = t00 * (1 - fx) + t10 * fx
    bot = t01 * (1 - fx) + t11 * fx
    return top * (1 - fy) + bot * fy


def render(vertices, faces, colors=None, size=256, azimuth=0.0, elevation=0.0,
           radius=1.9, fov=40.0, bg=0.5, supersample=1, uv=None, tex=None):
    """Return dict(rgb, mask, depth). colors: (N,3) float in 0..1."""
    V = np.asarray(vertices, np.float64)
    F = np.asarray(faces, np.int64)
    if colors is None:
        C = np.full((len(V), 3), 0.75)
    else:
        C = np.asarray(colors, np.float64)
        if C.max() > 1.5:
            C = C / 255.0
    S = size * supersample
    R, eye = view_matrix(camera_eye(azimuth, elevation, radius))
    P = (V - eye) @ R.T                     # camera space
    z = -P[:, 2]                            # forward depth
    fpx = (S / 2.0) / np.tan(np.radians(fov) / 2.0)
    with np.errstate(divide='ignore', invalid='ignore'):
        px = S / 2.0 + fpx * P[:, 0] / np.maximum(z, 1e-6)
        py = S / 2.0 - fpx * P[:, 1] / np.maximum(z, 1e-6)
    rgb = np.full((S, S, 3), bg, np.float64)
    depth = np.full((S, S), np.inf)
    mask = np.zeros((S, S), bool)

    # triangles fully behind camera are dropped
    tri_z = z[F]
    keep = (tri_z > 1e-3).all(axis=1)
    Fk = F[keep]
    if len(Fk) == 0:
        return {'rgb': rgb, 'mask': mask, 'depth': depth}

    x0 = np.floor(px[Fk].min(axis=1)).astype(int)
    x1 = np.ceil(px[Fk].max(axis=1)).astype(int)
    y0 = np.floor(py[Fk].min(axis=1)).astype(int)
    y1 = np.ceil(py[Fk].max(axis=1)).astype(int)
    np.clip(x0, 0, S - 1, out=x0); np.clip(x1, 0, S - 1, out=x1)
    np.clip(y0, 0, S - 1, out=y0); np.clip(y1, 0, S - 1, out=y1)

    for i in range(len(Fk)):
        a, b, c = Fk[i]
        ix0, ix1, iy0, iy1 = x0[i], x1[i], y0[i], y1[i]
        if ix1 < ix0 or iy1 < iy0:
            continue
        xs = np.arange(ix0, ix1 + 1) + 0.5
        ys = np.arange(iy0, iy1 + 1) + 0.5
        X, Y = np.meshgrid(xs, ys)
        x0p, y0p, x1p, y1p = px[a], py[a], px[b], py[b]
        x2p, y2p = px[c], py[c]
        d = (y1p - y2p) * (x0p - x2p) + (x2p - x1p) * (y0p - y2p)
        if abs(d) < 1e-12:
            continue
        l0 = ((y1p - y2p) * (X - x2p) + (x2p - x1p) * (Y - y2p)) / d
        l1 = ((y2p - y0p) * (X - x2p) + (x0p - x2p) * (Y - y2p)) / d
        l2 = 1.0 - l0 - l1
        inside = (l0 >= 0) & (l1 >= 0) & (l2 >= 0)
        if not inside.any():
            continue
        invz = l0 / z[a] + l1 / z[b] + l2 / z[c]
        zz = 1.0 / np.maximum(invz, 1e-12)
        sub = depth[iy0:iy1 + 1, ix0:ix1 + 1]
        upd = inside & (zz < sub)
        if not upd.any():
            continue
        sub[upd] = zz[upd]
        # perspective-correct barycentrics
        w0 = (l0 / z[a]) * zz
        w1 = (l1 / z[b]) * zz
        w2 = (l2 / z[c]) * zz
        if tex is not None and uv is not None:
            uu = w0 * uv[a, 0] + w1 * uv[b, 0] + w2 * uv[c, 0]
            vv = w0 * uv[a, 1] + w1 * uv[b, 1] + w2 * uv[c, 1]
            col = sample_texture(tex, uu, vv)
        else:
            col = (w0[..., None] * C[a] + w1[..., None] * C[b] + w2[..., None] * C[c])
        tgt = rgb[iy0:iy1 + 1, ix0:ix1 + 1]
        tgt[upd] = col[upd]
        m = mask[iy0:iy1 + 1, ix0:ix1 + 1]
        m |= upd

    if supersample > 1:
        rgb = rgb.reshape(size, supersample, size, supersample, 3).mean(axis=(1, 3))
        mask = mask.reshape(size, supersample, size, supersample).mean(axis=(1, 3)) > 0.5
        depth = depth.reshape(size, supersample, size, supersample).min(axis=(1, 3))
    return {'rgb': np.clip(rgb, 0, 1), 'mask': mask, 'depth': depth}


def turntable(vertices, faces, colors=None, size=320, n=4, elevation=10.0, radius=2.0):
    imgs = [render(vertices, faces, colors, size=size, azimuth=a, elevation=elevation, radius=radius)['rgb']
            for a in np.linspace(0, 360, n, endpoint=False)]
    return imgs


def grid(images, cols=None):
    n = len(images)
    cols = cols or n
    rows = int(np.ceil(n / cols))
    h, w = images[0].shape[:2]
    out = np.ones((rows * h, cols * w, 3))
    for i, im in enumerate(images):
        r, c = divmod(i, cols)
        out[r * h:(r + 1) * h, c * w:(c + 1) * w] = im
    return out


def save_png(arr, path):
    from PIL import Image
    a = (np.clip(arr, 0, 1) * 255).astype(np.uint8)
    Image.fromarray(a).save(path)
