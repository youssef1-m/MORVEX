"""Photo -> 3D pipeline (CPU).

Steps: cutout (U2Net) -> crop-to-subject -> TripoSR triplane reconstruction ->
marching-cubes mesh -> photo-projected vertex colour -> UV texture bake -> exports.
"""
import os, sys, time, types
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.environ.get('TRIPOSR_REPO') or os.path.join(HERE, 'tsr')
if not os.path.isdir(REPO):
    REPO = '/tmp/mv/tsr_repo'
def _first_dir(*cands):
    for c in cands:
        if c and os.path.isdir(c):
            return c
    return cands[0]


# Where the weights and models live. In the portable build they sit in weights/ beside app/,
# so that is the default; the environment variables stay for development.
_WEIGHTS_DEFAULT = _first_dir(os.path.join(os.path.dirname(HERE), 'weights'),
                              os.path.join(HERE, 'weights'), '/tmp/mv/dl')
WEIGHTS_DIR = os.environ.get('TRIPOSR_DIR') or _WEIGHTS_DEFAULT
MODELS = os.environ.get('MORVEX_MODELS') or _WEIGHTS_DEFAULT
_MODEL = None


SHIM = os.environ.get('MORVEX_SHIM') or HERE


def _stub():
    """tsr.utils imports rembg/imageio for features we do not use; torchmcubes is
    replaced by a scikit-image shim because it has no PyPI wheel for this build."""
    if SHIM not in sys.path:
        sys.path.insert(0, SHIM)
    for name, attrs in (
        ('rembg', {'new_session': lambda *a, **k: None, 'remove': lambda *a, **k: None}),
        ('imageio', {'mimsave': lambda *a, **k: None, 'imwrite': lambda *a, **k: None}),
    ):
        if name not in sys.modules:
            m = types.ModuleType(name)
            for k, v in attrs.items():
                setattr(m, k, v)
            sys.modules[name] = m


DTYPES = {'fp16': 'float16', 'bf16': 'bfloat16', 'fp32': 'float32'}


def load_model(device='cpu', weights=None, dtype='bf16'):
    global _MODEL
    if _MODEL is not None:
        return _MODEL
    _stub()
    if REPO not in sys.path:
        sys.path.insert(0, REPO)
    import torch
    # Threads: default to the core count, but allow an override. On shared CI vCPUs a high
    # thread count has measured catastrophically slower (same code, 11.7 s on a 2-core runner
    # against 961 s on a 4-core one), so MORVEX_THREADS=1 is the first thing to try there.
    _th = os.environ.get('MORVEX_THREADS')
    try:
        _n = int(_th) if _th else max(1, os.cpu_count() or 1)
    except Exception:
        _n = max(1, os.cpu_count() or 1)
    torch.set_num_threads(max(1, _n))
    torch.set_grad_enabled(False)
    from tsr.system import TSR
    from omegaconf import OmegaConf
    t0 = time.time()
    # keep the DINO config local so the app runs offline
    try:
        import tsr.models.tokenizers.image as _tokmod
        _dino = os.path.join(MODELS, 'dino')
        _tokmod.hf_hub_download = lambda repo_id, filename, **kw: os.path.join(_dino, filename)
    except Exception:
        pass
    cfg = OmegaConf.load(os.path.join(WEIGHTS_DIR, 'config.yaml'))
    OmegaConf.resolve(cfg)
    import torch as _t
    _dt = getattr(_t, DTYPES.get(dtype, 'float16'))
    wpath = os.path.join(WEIGHTS_DIR, os.path.basename(weights) if weights else 'model.ckpt')
    # weights are memory-mapped and assigned into a meta-device skeleton, so a 1.7 GB
    # checkpoint never has to exist twice in RAM (this box has 2 GB total).
    try:
        ckpt = _t.load(wpath, map_location='cpu', mmap=True, weights_only=True)
    except TypeError:
        ckpt = _t.load(wpath, map_location='cpu', mmap=True)
    with _t.device('meta'):
        model = TSR(cfg)
    missing, unexpected = model.load_state_dict(ckpt, assign=True, strict=False)
    del ckpt
    _meta = [n for n, b in model.named_buffers() if b.device.type == 'meta']
    model.image_tokenizer.register_buffer(
        'image_mean', _t.tensor([0.485, 0.456, 0.406]).reshape(1, 1, 3, 1, 1).to(_dt), persistent=False)
    model.image_tokenizer.register_buffer(
        'image_std', _t.tensor([0.229, 0.224, 0.225]).reshape(1, 1, 3, 1, 1).to(_dt), persistent=False)
    model._mv_dtype = _dt
    model._mv_missing = list(missing)
    model._mv_meta_buffers = _meta
    import gc; gc.collect()
    model.eval()
    try:
        model.renderer.set_chunk_size(8192)
    except Exception:
        pass
    _MODEL = model
    return model


def rss_mb():
    try:
        with open('/proc/self/statm') as f:
            return round(int(f.read().split()[1]) * 4096 / 1048576.0, 1)
    except Exception:
        return None


def peak_rss_mb():
    try:
        with open('/proc/self/status') as f:
            for line in f:
                if line.startswith('VmHWM'):
                    return round(int(line.split()[1]) / 1024.0, 1)
    except Exception:
        pass
    return None


def fp32_decoder(model):
    """grid_sample has no bf16 CPU kernel, so decoder queries run in fp32."""
    try:
        model.decoder.float()
    except Exception:
        pass
    return model


def extract_mesh(model, scene_code, resolution=256, threshold=25.0, slab=32, mc_backend='auto'):
    """Marching cubes over the triplane density field, evaluated in z-slabs to bound RAM."""
    import torch
    R = resolution
    radius = float(model.renderer.cfg.radius)
    dbg = os.environ.get('MORVEX_DEBUG')
    if dbg: print('dbg: fp32 decoder', flush=True)
    fp32_decoder(model)
    scene_code = scene_code.float()
    if dbg: print('dbg: start density slabs', flush=True)
    lin = torch.linspace(0.0, 1.0, R)
    dens = np.empty((R, R, R), np.float32)
    for z0 in range(0, R, slab):
        z1 = min(R, z0 + slab)
        x, y, z = torch.meshgrid(lin, lin, lin[z0:z1], indexing='ij')
        pts = torch.stack([x, y, z], dim=-1).reshape(-1, 3)
        pts = pts * (2.0 * radius) - radius
        out = model.renderer.query_triplane(model.decoder, pts, scene_code)['density_act']
        out = out.float()
        dens[:, :, z0:z1] = out.reshape(R, R, z1 - z0).cpu().numpy()
        del pts, out
    if dbg: print('dbg: density done', flush=True)
    used = mc_backend
    verts = faces = None
    if used in ('auto', 'torchmcubes'):
        try:
            import torchmcubes
            v, f = torchmcubes.marching_cubes(torch.from_numpy(dens), float(threshold))
            v = v[..., [2, 1, 0]].numpy() / (R - 1.0)
            verts, faces = v, f.numpy()
            used = 'torchmcubes'
        except Exception:
            if mc_backend == 'torchmcubes':
                raise
            used = 'skimage'
    if verts is None:
        from skimage import measure
        v, f, _, _ = measure.marching_cubes(dens, level=float(threshold),
                                            spacing=(1.0 / (R - 1),) * 3)
        verts, faces = v, f
        used = 'skimage'
    if dbg: print('dbg: mc done', used, verts.shape, flush=True)
    pos = verts * (2.0 * radius) - radius
    return pos.astype(np.float32), faces.astype(np.int64), used


def vertex_colors(model, scene_code, pos):
    import torch
    fp32_decoder(model)
    scene_code = scene_code.float()
    t = torch.from_numpy(pos.astype(np.float32))
    out = []
    for i in range(0, len(t), 65536):
        out.append(model.renderer.query_triplane(model.decoder, t[i:i + 65536], scene_code)['color'].float())
    col = torch.cat(out, 0).cpu().numpy()
    return (np.clip(col, 0, 1) * 255).astype(np.uint8)


def project_photo_colors(pos, normals, rgb, fov=40.0, dist=1.9, front_only=True):
    """Colour each vertex from the input photo, projected with TripoSR's front camera."""
    h, w = rgb.shape[:2]
    depth = dist - pos[:, 0]
    tan = np.tan(np.radians(fov) / 2.0)
    u = 0.5 + 0.5 * (pos[:, 1] / np.maximum(depth, 1e-6)) / tan
    v = 0.5 - 0.5 * (pos[:, 2] / np.maximum(depth, 1e-6)) / tan
    inside = (u >= 0) & (u <= 1) & (v >= 0) & (v <= 1) & (depth > 0)
    xi = np.clip((u * (w - 1)).astype(int), 0, w - 1)
    yi = np.clip((v * (h - 1)).astype(int), 0, h - 1)
    cols = rgb[yi, xi].astype(np.uint8)
    ok = inside
    if front_only:
        view = np.stack([dist - pos[:, 0], -pos[:, 1], -pos[:, 2]], 1)
        facing = (normals * view).sum(1) > 0
        ok = ok & facing
    return cols, ok


def apply_crop_box(rgb, alpha, box):
    """box = (x0, y0, x1, y1) as fractions of the image; keeps only that region."""
    h, w = rgb.shape[:2]
    x0 = int(max(0.0, min(box[0], box[2])) * w)
    x1 = int(min(1.0, max(box[0], box[2])) * w)
    y0 = int(max(0.0, min(box[1], box[3])) * h)
    y1 = int(min(1.0, max(box[1], box[3])) * h)
    if x1 - x0 < 8 or y1 - y0 < 8:
        return rgb, alpha
    return rgb[y0:y1, x0:x1], alpha[y0:y1, x0:x1]


def run(image_path, outdir, mc=256, texture_res=1024, crop=True, do_texture=True,
        seg_model='u2net', weights=None, low_ram=False, size_mm=100.0, timings=None,
        project=True, name=None, smooth=2, dtype='bf16', crop_box=None, clean=True,
        formats=None, carve=False, isolate=True):
    import trimesh
    from PIL import Image
    import cutout, texture, render, metrics

    timings = timings if timings is not None else {}
    os.makedirs(outdir, exist_ok=True)
    name = name or os.path.splitext(os.path.basename(image_path))[0]

    t = time.time()
    _im = Image.open(image_path)
    rgb_in = np.asarray(_im.convert('RGB'), np.uint8)
    seg_path = os.path.join(MODELS, 'u2net.onnx' if seg_model == 'u2net' else 'silueta.onnx')
    seg = cutout.Segmenter(seg_path)
    alpha = cutout.embedded_alpha(_im)
    if alpha is None:
        alpha = cutout.subject_mask(seg.mask(rgb_in), isolate=isolate)
    if crop_box:
        # manual subject box first, then segment inside it: the user knows which
        # object they mean, the model does not
        rgb_in, alpha = apply_crop_box(rgb_in, alpha, crop_box)
        alpha = cutout.subject_mask(seg.mask(rgb_in), isolate=isolate)
    rgb, alpha = cutout.prepare(rgb_in, seg, crop=crop, out_size=512, alpha=alpha)
    Image.fromarray(rgb).save(os.path.join(outdir, 'input_prepared.png'))
    Image.fromarray((alpha * 255).astype(np.uint8)).save(os.path.join(outdir, 'mask.png'))
    timings['prep_s'] = round(time.time() - t, 1)

    t = time.time()
    model = load_model(weights=weights, dtype=dtype)
    timings['model_load_s'] = round(time.time() - t, 1)
    timings['dtype'] = dtype

    import torch
    cond = cutout.composite_gray(rgb, alpha)
    t = time.time()
    import torch as _t2
    _dt = getattr(model, '_mv_dtype', _t2.float32)
    scene = model([_t2.from_numpy(cond.astype(np.float32)).to(_dt)], device='cpu')
    timings['reconstruct_s'] = round(time.time() - t, 1)

    t = time.time()
    pos, faces, backend = extract_mesh(model, scene[0], resolution=mc,
                                       slab=8)
    timings['mesh_s'] = round(time.time() - t, 1)
    timings['mc_backend'] = backend

    t = time.time()
    mesh = trimesh.Trimesh(vertices=pos, faces=faces, process=True, validate=True)
    raw_faces = int(len(mesh.faces))
    clean_stats = None
    if clean:
        import cleanup as _cleanup
        mesh, clean_stats = _cleanup.clean(mesh, smooth=0, log=print)
        # Carving to the photo silhouette is available but off by default: measured on the
        # astronaut photo it removed 100 of 96,512 faces and left the flaps, while breaking
        # watertightness. It only helps when the artifact sticks out past the outline.
        if carve:
            mesh, carve_stats = _cleanup.carve_to_silhouette(mesh, alpha, log=print)
            clean_stats.update(carve_stats)
        if smooth:
            mesh = _cleanup._smooth(mesh, iterations=int(smooth))
        clean_stats['smooth_iterations'] = int(smooth)
    vcol = vertex_colors(model, scene[0], np.asarray(mesh.vertices))
    timings['color_s'] = round(time.time() - t, 1)

    # photo-projected colour for the front-facing part (sharper than triplane colour)
    use_cols = vcol
    if project:
        t = time.time()
        mesh.vertex_normals
        pc, ok = project_photo_colors(np.asarray(mesh.vertices), np.asarray(mesh.vertex_normals), rgb)
        merged = vcol.copy()
        merged[ok] = pc[ok]
        use_cols = merged
        timings['project_s'] = round(time.time() - t, 1)
        timings['project_coverage'] = round(float(ok.mean()), 3)

    out = {}
    import exporters
    tex_path = None
    textured = None
    if do_texture:
        t = time.time()
        uvs, tfaces, vmap = texture.unwrap(mesh.vertices, mesh.faces)
        tex, _cover = texture.bake_vertex_colors(uvs, tfaces, use_cols[vmap], res=texture_res)
        timings['texture_s'] = round(time.time() - t, 1)
        from PIL import Image as _I
        tex_img = _I.fromarray(tex)
        tex_path = os.path.join(outdir, name + '_texture.png')
        tex_img.save(tex_path)
        textured = trimesh.Trimesh(vertices=np.asarray(mesh.vertices)[vmap], faces=tfaces,
                                   process=False)
        textured.visual = trimesh.visual.TextureVisuals(uv=uvs, image=tex_img)
        out['texture_px'] = texture_res
    else:
        mesh.visual = trimesh.visual.ColorVisuals(vertex_colors=use_cols)
    files = exporters.export_all(mesh, outdir, name, formats=formats,
                                 texture_png=tex_path, textured_mesh=textured,
                                 size_mm=size_mm, log=print)
    out['files'] = files['written']
    out['formats_skipped'] = files['skipped']
    out['formats_colour'] = files['colour']
    out['formats_geometry_only'] = files['geometry_only']
    stl_path = files['written'].get('stl')
    glb_path = files['written'].get('glb')
    obj_path = files['written'].get('obj')

    stats = metrics.mesh_stats(mesh)
    out.update({
        'faces': stats['faces'], 'vertices': stats['vertices'],
        'watertight': stats['watertight'],
        'bbox_mm': [round(float(x) * (size_mm / max(float(max(mesh.extents)), 1e-9)), 1)
                    for x in mesh.extents],
        'mc': mc, 'seg': seg_model, 'crop': bool(crop),
        'peak_rss_mb': peak_rss_mb(),
        'cleanup': clean_stats,
        'raw_faces': raw_faces,
    })
    # preview + fidelity numbers against the input photo
    t = time.time()
    r = render.render(np.asarray(mesh.vertices), np.asarray(mesh.faces),
                      use_cols, size=512, azimuth=0, elevation=0)
    out['silhouette_iou'] = round(metrics.silhouette_agreement(r['mask'], alpha), 4)
    out['color_rmse'] = round(metrics.color_rmse(r['rgb'], cutout.composite_gray(rgb, alpha), r['mask']), 4)
    # scale-invariant view of the same two numbers: both sides cropped to their own
    # subject box, so a mesh printed slightly small or large is not scored as a shape error
    try:
        a_iou, a_rmse = metrics.aligned_compare(r['rgb'], r['mask'], cutout.composite_gray(rgb, alpha), alpha)
        out['silhouette_iou_aligned'] = round(float(a_iou), 4)
        out['color_rmse_aligned'] = round(float(a_rmse), 4)
    except Exception:
        pass
    prev = render.grid([render.render(np.asarray(mesh.vertices), np.asarray(mesh.faces), use_cols,
                                      size=320, azimuth=a, elevation=12)['rgb']
                        for a in (0, 90, 180, 270)], cols=4)
    render.save_png(prev, os.path.join(outdir, 'preview.png'))
    timings['metrics_s'] = round(time.time() - t, 1)
    out['preview'] = os.path.join(outdir, 'preview.png')
    return out
