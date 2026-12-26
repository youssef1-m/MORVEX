"""Mesh cleanup: the cheap, honest wins on a generated mesh.

A TripoSR-style field always leaves a few problems: little islands floating next to the
object, holes where the field dipped below the isosurface, and stair-stepping from marching
cubes. None of that is shape, so removing it is not cheating. It is also all measurable:
this module reports exactly what it removed.
"""
import numpy as np


def _largest_components(mesh, keep_ratio=0.02):
    """Drop islands that are tiny next to the main body. Returns (mesh, removed_count)."""
    try:
        comps = mesh.split(only_watertight=False)
    except Exception:
        return mesh, 0
    if len(comps) <= 1:
        return mesh, 0
    faces = np.array([len(c.faces) for c in comps])
    biggest = faces.max()
    keep = [i for i, f in enumerate(faces) if f >= max(biggest * keep_ratio, 32)]
    if len(keep) == len(comps):
        return mesh, 0
    import trimesh
    kept = trimesh.util.concatenate([comps[i] for i in keep])
    return kept, len(comps) - len(keep)


def _fill_holes(mesh, max_edges=120):
    """Close holes up to max_edges boundary edges. Returns (mesh, holes_closed)."""
    before = len(mesh.faces)
    try:
        import trimesh
        trimesh.repair.fill_holes(mesh)
        trimesh.repair.fix_normals(mesh)
    except Exception:
        return mesh, 0
    return mesh, max(0, len(mesh.faces) - before)


def _smooth(mesh, iterations=2, lam=0.5):
    if iterations <= 0:
        return mesh
    try:
        import trimesh
        trimesh.smoothing.filter_taubin(mesh, lamb=lam, nu=-0.53, iterations=int(iterations))
    except Exception:
        pass
    return mesh


def clean(mesh, fill=True, islands=True, smooth=2, log=print):
    """Run the cleanup and report what changed, in numbers.

    Order matters: islands first (so holes left by removing them are not filled back),
    then holes, then a light Taubin smooth, which shrinks nothing.
    """
    import trimesh
    stats = {'faces_before': int(len(mesh.faces)), 'islands_removed': 0,
             'holes_closed': 0, 'smooth_iterations': int(smooth)}
    if islands:
        mesh, removed = _largest_components(mesh)
        stats['islands_removed'] = int(removed)
    if fill:
        mesh, closed = _fill_holes(mesh)
        stats['holes_closed'] = int(closed)
    if smooth:
        mesh = _smooth(mesh, iterations=smooth)
    mesh.process(validate=True)
    stats['faces_after'] = int(len(mesh.faces))
    try:
        stats['watertight_after'] = bool(mesh.is_watertight)
    except Exception:
        stats['watertight_after'] = None
    log('cleanup: islands removed %d, holes closed %d faces, smooth %d, faces %d -> %d'
        % (stats['islands_removed'], stats['holes_closed'], stats['smooth_iterations'],
           stats['faces_before'], stats['faces_after']))
    return mesh, stats


def carve_to_silhouette(mesh, alpha, fov=40.0, dist=1.9, margin_px=2, log=print):
    """Delete surface that projects outside the object in the photo.

    This is the honest fix for flaps: geometry the camera could not have seen cannot be part of
    the silhouette. Only faces turned towards the camera are judged, because a single photo says
    nothing about the back of the object.
    """
    import numpy as np
    try:
        from scipy.ndimage import binary_dilation
    except Exception:
        binary_dilation = None
    a = np.asarray(alpha, np.float64)
    if a.ndim != 2 or a.max() <= 0:
        return mesh, {'carved_faces': 0, 'note': 'no mask'}
    mask = a > 0.5
    if binary_dilation is not None and margin_px:
        mask = binary_dilation(mask, iterations=int(margin_px))
    h, w = mask.shape
    cen = np.asarray(mesh.triangles_center, np.float64)
    nrm = np.asarray(mesh.face_normals, np.float64)
    depth = dist - cen[:, 0]
    tan = np.tan(np.radians(fov) / 2.0)
    u = 0.5 + 0.5 * (cen[:, 1] / np.maximum(depth, 1e-6)) / tan
    v = 0.5 - 0.5 * (cen[:, 2] / np.maximum(depth, 1e-6)) / tan
    inside_frame = (u >= 0) & (u <= 1) & (v >= 0) & (v <= 1) & (depth > 0)
    xi = np.clip((u * (w - 1)).astype(int), 0, w - 1)
    yi = np.clip((v * (h - 1)).astype(int), 0, h - 1)
    in_mask = np.zeros(len(cen), bool)
    in_mask[inside_frame] = mask[yi[inside_frame], xi[inside_frame]]
    view = np.stack([dist - cen[:, 0], -cen[:, 1], -cen[:, 2]], 1)
    facing = (nrm * view).sum(1) > 0
    drop = facing & ~in_mask
    if not drop.any():
        log('carve: nothing outside the silhouette (%d faces checked)' % len(cen))
        return mesh, {'carved_faces': 0, 'checked': int(len(cen))}
    faces = np.asarray(mesh.faces)[~drop]
    used = np.unique(faces)
    remap = np.full(len(mesh.vertices), -1, dtype=np.int64)
    remap[used] = np.arange(len(used))
    import trimesh
    carved = trimesh.Trimesh(vertices=np.asarray(mesh.vertices)[used], faces=remap[faces],
                             process=False)
    log('carve: removed %d of %d faces outside the photo silhouette'
        % (int(drop.sum()), len(cen)))
    return carved, {'carved_faces': int(drop.sum()), 'checked': int(len(cen))}
