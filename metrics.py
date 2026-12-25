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


def _crop_to_bbox(img, mask, size=256):
    ys, xs = np.where(mask)
    if len(xs) == 0:
        return None, None
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    sub_img = img[y0:y1, x0:x1]
    sub_mask = mask[y0:y1, x0:x1]
    from PIL import Image
    im = Image.fromarray((np.clip(sub_img, 0, 1) * 255).astype(np.uint8)).resize((size, size), Image.BILINEAR)
    mk = Image.fromarray((sub_mask.astype(np.uint8) * 255)).resize((size, size), Image.NEAREST)
    return np.asarray(im, np.float64) / 255.0, np.asarray(mk) > 127


def aligned_compare(render_rgb, render_mask, target_rgb, target_alpha, size=256):
    """Scale-invariant comparison: crop both to their subject box, resize, then score.
    The mesh is always printed at a chosen size, so absolute framing is not the question;
    shape and colour are."""
    a_img, a_mask = _crop_to_bbox(np.asarray(render_rgb, np.float64), np.asarray(render_mask, bool), size)
    b_img, b_mask = _crop_to_bbox(np.asarray(target_rgb, np.float64), np.asarray(target_alpha, np.float64) > 0.5, size)
    if a_img is None or b_img is None:
        return float('nan'), float('nan')
    inter = np.logical_and(a_mask, b_mask)
    union = np.logical_or(a_mask, b_mask)
    iou = float(inter.sum() / max(union.sum(), 1))
    if inter.sum() == 0:
        return iou, float('nan')
    d = a_img[inter] - b_img[inter]
    return iou, float(np.sqrt((d ** 2).mean()))
