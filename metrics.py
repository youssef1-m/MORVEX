"""Measurable quality checks against the input photo (no opinion, just numbers)."""
import numpy as np


def iou(mask_a, mask_b):
    a = np.asarray(mask_a, bool); b = np.asarray(mask_b, bool)
    inter = np.logical_and(a, b).sum()
    union = np.logical_or(a, b).sum()
    return float(inter / union) if union else 0.0


def color_rmse(render_rgb, target_rgb, mask):
    """RMSE over the pixels where the model exists (0..1 scale)."""
    m = np.asarray(mask, bool)
    if m.sum() == 0:
        return float('nan')
    d = (np.asarray(render_rgb, np.float64)[m] - np.asarray(target_rgb, np.float64)[m])
    return float(np.sqrt((d ** 2).mean()))


def silhouette_agreement(render_mask, alpha):
    return iou(render_mask, alpha > 0.5)


def mesh_stats(mesh):
    return {
        'faces': int(len(mesh.faces)),
        'vertices': int(len(mesh.vertices)),
        'watertight': bool(getattr(mesh, 'is_watertight', False)),
        'bbox_mm': [round(float(x), 1) for x in mesh.extents],
    }
