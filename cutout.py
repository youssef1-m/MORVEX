"""Background removal + crop-to-subject.

Two ONNX models are supported: the full U2Net (u2net.onnx, 176 MB) and the
small Silueta (silueta.onnx, 44 MB). Full U2Net keeps thin parts (fingers,
straps, antennas) that the small model drops.
"""
import numpy as np
from PIL import Image

_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_STD = np.array([0.229, 0.224, 0.225], np.float32)


class Segmenter:
    def __init__(self, model_path, size=320):
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.sess = ort.InferenceSession(model_path, sess_options=opts,
                                         providers=['CPUExecutionProvider'])
        self.input_name = self.sess.get_inputs()[0].name
        self.size = size

    def mask(self, rgb):
        """rgb: HxWx3 uint8 -> HxW float32 mask in 0..1"""
        im = Image.fromarray(rgb).resize((self.size, self.size), Image.BILINEAR)
        x = np.asarray(im, np.float32) / 255.0
        x = (x - _MEAN) / _STD
        x = np.transpose(x, (2, 0, 1))[None]
        out = self.sess.run(None, {self.input_name: x})[0]
        m = out[0, 0]
        m = (m - m.min()) / max(m.max() - m.min(), 1e-6)
        m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).resize(
            (rgb.shape[1], rgb.shape[0]), Image.BILINEAR), np.float32) / 255.0
        return m


def harden(m, lo=0.05, hi=0.95):
    a = m.copy()
    a[a < lo] = 0.0
    a[a > hi] = 1.0
    return a



def subject_mask(m, lo=0.05, hi=0.95, isolate=True):
    """Turn a raw u2net probability map into a usable cut-out mask.

    The raw map is soft: on a desk photo the whole desk sits at 0.5-0.7, so a
    plain threshold-and-keep leaves the clutter in the conditioning image and
    the model reconstructs the clutter too. Binarise at 0.5, close small gaps,
    then keep the largest connected blob (and any blob whose bounding box sits
    inside it) so separate objects in the frame are dropped.
    """
    a = (harden(m, lo, hi) > 0.5)
    try:
        from scipy.ndimage import binary_closing, binary_opening, label
    except Exception:
        return a.astype(np.float32)
    b = binary_closing(a, iterations=2)
    b = binary_opening(b, iterations=1)
    if not isolate:
        return b.astype(np.float32)
    lab, n = label(b)
    if n <= 1:
        return b.astype(np.float32)
    sizes = np.bincount(lab.ravel())
    sizes[0] = 0
    big = int(sizes.argmax())
    ys, xs = np.where(lab == big)
    y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
    keep = np.zeros(n + 1, bool)
    keep[big] = True
    for i in range(1, n + 1):
        if i == big:
            continue
        yy, xx = np.where(lab == i)
        if yy.min() >= y0 and yy.max() <= y1 and xx.min() >= x0 and xx.max() <= x1:
            keep[i] = True
    return keep[lab].astype(np.float32)


def subject_bbox(m, thresh=0.5, margin=0.06, min_frac=0.02):
    """Bounding box of the subject with a relative margin, clamped to the image."""
    ys, xs = np.where(m > thresh)
    h, w = m.shape
    if len(xs) == 0 or (np.ptp(xs) * np.ptp(ys)) < min_frac * w * h:
        return 0, 0, w, h
    x0, x1 = xs.min(), xs.max()
    y0, y1 = ys.min(), ys.max()
    bw, bh = x1 - x0, y1 - y0
    side = max(bw, bh)
    mx = int(round(side * margin))
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    side2 = side + 2 * mx
    x0 = int(round(cx - side2 / 2)); x1 = int(round(cx + side2 / 2))
    y0 = int(round(cy - side2 / 2)); y1 = int(round(cy + side2 / 2))
    return max(0, x0), max(0, y0), min(w, x1), min(h, y1)


def crop_square(rgb, alpha, box):
    x0, y0, x1, y1 = box
    c_rgb = rgb[y0:y1, x0:x1]
    c_a = alpha[y0:y1, x0:x1]
    h, w = c_a.shape
    side = max(h, w)
    out_rgb = np.full((side, side, 3), 128, np.uint8)
    out_a = np.zeros((side, side), np.float32)
    oy, ox = (side - h) // 2, (side - w) // 2
    out_rgb[oy:oy + h, ox:ox + w] = c_rgb
    out_a[oy:oy + h, ox:ox + w] = c_a
    return out_rgb, out_a


def embedded_alpha(img):
    """If the photo already carries a real alpha channel, use it instead of guessing:
    running a segmentation model on an already-cut-out PNG is worse than trusting it."""
    try:
        if img.mode in ('RGBA', 'LA'):
            a = np.asarray(img.convert('RGBA'))[:, :, 3].astype(np.float32) / 255.0
            if a.min() < 0.9 and (a < 0.5).mean() > 0.02:
                return a
    except Exception:
        pass
    return None


def prepare(rgb, seg, crop=True, out_size=512, alpha=None):
    """rgb uint8 HxWx3 -> (rgb512 uint8, alpha512 float32) composited-ready."""
    if alpha is None:
        alpha = subject_mask(seg.mask(rgb))
    if crop:
        box = subject_bbox(alpha)
        rgb, alpha = crop_square(rgb, alpha, box)
    im = Image.fromarray(rgb).resize((out_size, out_size), Image.LANCZOS)
    am = Image.fromarray((alpha * 255).astype(np.uint8)).resize((out_size, out_size), Image.LANCZOS)
    return np.asarray(im, np.uint8), np.asarray(am, np.float32) / 255.0


def composite_gray(rgb, alpha, bg=0.5):
    x = rgb.astype(np.float32) / 255.0
    a = alpha[..., None]
    return x * a + (1.0 - a) * bg
