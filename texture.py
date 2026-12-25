"""UV unwrap (xatlas) + bake a real texture image from vertex colours."""
import numpy as np


def unwrap(vertices, faces, method='cylindrical'):
    """UV unwrap. xatlas is tried first; it segfaults on some CPU builds, so the
    default falls back to a cylindrical unwrap with seam splitting that is pure numpy."""
    V = np.asarray(vertices, np.float32)
    F = np.asarray(faces, np.int64)
    if method in ('auto', 'xatlas'):  # opt-in only: it segfaults on some CPU builds
        try:
            import xatlas
            vmapping, indices, uvs = xatlas.parametrize(np.ascontiguousarray(V),
                                                        np.ascontiguousarray(F.astype(np.uint32)))
            return np.asarray(uvs, np.float32), np.asarray(indices, np.uint32), np.asarray(vmapping)
        except Exception:
            if method == 'xatlas':
                raise
    return cylindrical_uv(V, F)


def cylindrical_uv(V, F):
    """Wrap the mesh around its Z axis; triangles crossing the seam get duplicated
    vertices so no triangle smears across the whole texture."""
    cx, cy = float(V[:, 0].mean()), float(V[:, 1].mean())
    x = V[:, 0] - cx
    y = V[:, 1] - cy
    u = (np.arctan2(y, x) / (2 * np.pi)) % 1.0
    zmin, zmax = float(V[:, 2].min()), float(V[:, 2].max())
    v = (V[:, 2] - zmin) / max(zmax - zmin, 1e-9)
    verts = V.copy()
    uvs = np.stack([u, v], 1).astype(np.float32)
    faces = []
    extra_u, extra_v, dup_src = [], [], []
    for tri in F:
        uu = uvs[tri, 0]
        if uu.max() - uu.min() > 0.5:
            shifted = np.where(uu < 0.5, uu + 1.0, uu)
            new_idx = []
            for k, vi in enumerate(tri):
                if uu[k] < 0.5:
                    new_idx.append(len(verts))
                    verts = np.vstack([verts, V[vi]])
                    extra_u.append(shifted[k]); extra_v.append(uvs[vi, 1]); dup_src.append(vi)
                else:
                    new_idx.append(vi)
            faces.append(new_idx)
        else:
            faces.append(list(tri))
    if extra_u:
        uvs = np.vstack([uvs, np.stack([extra_u, extra_v], 1).astype(np.float32)])
    vmapping = np.concatenate([np.arange(len(V)), np.asarray(dup_src, np.int64)]) \
        if dup_src else np.arange(len(V))
    return uvs.astype(np.float32), np.asarray(faces, np.uint32), vmapping.astype(np.int64)


def bake_vertex_colors(uvs, faces, colors, res=1024):
    """Rasterize per-vertex colours into a UV texture. Returns HxWx3 uint8 + coverage mask."""
    tex = np.zeros((res, res, 3), np.float32)
    cover = np.zeros((res, res), bool)
    C = np.asarray(colors, np.float64)
    if C.max() > 1.5:
        C = C / 255.0
    F = np.asarray(faces, np.int64)
    U = np.asarray(uvs, np.float64)
    # 1-texel padding to stop seams bleeding
    px = np.clip((U[:, 0] * (res - 1)), 0, res - 1)
    py = np.clip(((1.0 - U[:, 1]) * (res - 1)), 0, res - 1)
    x0 = np.floor(px[F].min(axis=1)).astype(int) - 1
    x1 = np.ceil(px[F].max(axis=1)).astype(int) + 1
    y0 = np.floor(py[F].min(axis=1)).astype(int) - 1
    y1 = np.ceil(py[F].max(axis=1)).astype(int) + 1
    np.clip(x0, 0, res - 1, out=x0); np.clip(x1, 0, res - 1, out=x1)
    np.clip(y0, 0, res - 1, out=y0); np.clip(y1, 0, res - 1, out=y1)
    for i in range(len(F)):
        a, b, c = F[i]
        ix0, ix1, iy0, iy1 = x0[i], x1[i], y0[i], y1[i]
        if ix1 < ix0 or iy1 < iy0:
            continue
        xs = np.arange(ix0, ix1 + 1) + 0.5
        ys = np.arange(iy0, iy1 + 1) + 0.5
        X, Y = np.meshgrid(xs, ys)
        x0p, y0p = px[a], py[a]
        x1p, y1p = px[b], py[b]
        x2p, y2p = px[c], py[c]
        d = (y1p - y2p) * (x0p - x2p) + (x2p - x1p) * (y0p - y2p)
        if abs(d) < 1e-12:
            continue
        l0 = ((y1p - y2p) * (X - x2p) + (x2p - x1p) * (Y - y2p)) / d
        l1 = ((y2p - y0p) * (X - x2p) + (x0p - x2p) * (Y - y2p)) / d
        l2 = 1.0 - l0 - l1
        inside = (l0 >= -0.02) & (l1 >= -0.02) & (l2 >= -0.02)
        if not inside.any():
            continue
        col = (l0[..., None] * C[a] + l1[..., None] * C[b] + l2[..., None] * C[c])
        tgt = tex[iy0:iy1 + 1, ix0:ix1 + 1]
        cov = cover[iy0:iy1 + 1, ix0:ix1 + 1]
        tgt[inside] = col[inside]
        cov |= inside
    # fill empty texels from nearest covered texel (simple dilation pass)
    for _ in range(4):
        empty = ~cover
        if not empty.any():
            break
        acc = np.zeros_like(tex); cnt = np.zeros((res, res), np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            sh_t = np.roll(tex, (dy, dx), axis=(0, 1))
            sh_c = np.roll(cover, (dy, dx), axis=(0, 1)).astype(np.float32)
            acc += sh_t * sh_c[..., None]; cnt += sh_c
        fill = empty & (cnt > 0)
        tex[fill] = acc[fill] / cnt[fill][..., None]
        cover |= fill
    return (np.clip(tex, 0, 1) * 255).astype(np.uint8), cover
