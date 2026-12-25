"""Symmetry prior for single-photo reconstruction.

A single photo says nothing about the back. If the object is plausibly symmetric,
mirroring the visible half across the view plane gives a better guess than the
network's invented back. If it is not symmetric, mirroring is a lie, so the
silhouette-symmetry score gates it: the photo itself has to look symmetric
left-to-right before the mirror is allowed to run.

This is a prior, not inference. The README says so.
"""
import numpy as np


def silhouette_symmetry(alpha, thresh=0.5):
    """IoU between the subject mask and its horizontal flip. 1.0 = perfectly symmetric."""
    m = np.asarray(alpha, np.float64) > thresh
    if m.sum() == 0:
        return 0.0
    f = m[:, ::-1]
    inter = np.logical_and(m, f).sum()
    union = np.logical_or(m, f).sum()
    return float(inter / max(union, 1))


def mirror_mesh(mesh, axis=0, cap=True, seam_smooth=2):
    """Keep the half facing the camera (+axis), mirror it, and weld the seam.

    TripoSR's frame puts the camera on +X for the input view, so the plane through
    the origin perpendicular to X is the mirror plane.
    """
    import trimesh
    normal = np.zeros(3)
    normal[axis] = 1.0
    # mirror about the plane through the mesh centroid, not x=0: the object is not
    # necessarily centred on the origin, and a wrong plane duplicates the geometry
    c = float(np.asarray(mesh.vertices)[:, axis].mean())
    origin = np.zeros(3)
    origin[axis] = c
    half = trimesh.intersections.slice_mesh_plane(mesh, plane_normal=normal,
                                                 plane_origin=origin, cap=cap)
    if half is None or len(half.faces) == 0:
        return mesh, False
    mirrored = half.copy()
    T = np.eye(4)
    T[axis, axis] = -1.0
    T[axis, 3] = 2.0 * c
    mirrored.apply_transform(T)
    # reversing the reflection restores outward winding
    mirrored.invert()
    merged = trimesh.util.concatenate([half, mirrored])
    merged.merge_vertices()
    merged.remove_unreferenced_vertices()
    merged.fix_normals()
    if seam_smooth:
        try:
            band = np.abs(np.asarray(merged.vertices)[:, axis]) < 0.02
            if band.any():
                trimesh.smoothing.filter_taubin(merged, iterations=int(seam_smooth),
                                                lamb=0.5, nu=-0.53,
                                                vertex_list=np.where(band)[0])
        except Exception:
            pass
    return merged, True


def apply(mesh, alpha, mode='auto', min_score=0.90, axis=0):
    """mode: 'auto' (gate on the photo), 'on' (force), 'off' (skip)."""
    score = silhouette_symmetry(alpha)
    if mode == 'off':
        return mesh, {'symmetry': False, 'score': round(score, 3), 'reason': 'off'}
    if mode == 'auto' and score < min_score:
        return mesh, {'symmetry': False, 'score': round(score, 3), 'reason': 'not symmetric enough'}
    out, ok = mirror_mesh(mesh, axis=axis)
    return out, {'symmetry': bool(ok), 'score': round(score, 3),
                 'reason': 'mirrored' if ok else 'mirror failed'}
