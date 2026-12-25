"""Stage-wise runner: one process per step so a 1-core / 2 GB box can finish.

  python stage.py recon  <image> <tag> [--seg u2net] [--crop] [--dtype fp16]
  python stage.py mesh   <tag> [--mc 256] [--texture 1024] [--project]
Prints one JSON line per stage with timings.
"""
import argparse, json, os, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.environ.get('MORVEX_OUT', '/tmp/mv/out')


def main():
    if '--version' in sys.argv:
        from version import VERSION
        print(f'MORVEX {VERSION}')
        return
    ap = argparse.ArgumentParser()
    ap.add_argument('stage')
    ap.add_argument('args', nargs='*')
    ap.add_argument('--mc', type=int, default=256)
    ap.add_argument('--texture', type=int, default=1024)
    ap.add_argument('--seg', default='u2net')
    ap.add_argument('--no-crop', action='store_true')
    ap.add_argument('--dtype', default='bf16')
    ap.add_argument('--no-project', action='store_true')
    ap.add_argument('--smooth', type=int, default=0)
    ap.add_argument('--weights', default='/tmp/mv/dl/model_bf16.ckpt')
    ap.add_argument('--version', action='store_true')
    ap.add_argument('--crop-box', default=None, help='x0,y0,x1,y1 as 0-1 fractions')
    ap.add_argument('--symmetry', default='auto', choices=['auto', 'on', 'off'])
    a = ap.parse_args()
    from version import VERSION
    if a.version:
        print(f'MORVEX {VERSION}')
        return
    import pipeline, cutout, render, metrics
    from PIL import Image
    t0 = time.time()

    if a.stage == 'recon':
        img, tag = a.args[0], a.args[1]
        d = os.path.join(OUT, tag)
        os.makedirs(d, exist_ok=True)
        _im = Image.open(img)
        rgb_in = np.asarray(_im.convert('RGB'), np.uint8)
        seg = cutout.Segmenter(os.path.join(pipeline.MODELS, 'u2net.onnx' if a.seg == 'u2net' else 'silueta.onnx'))
        alpha = cutout.embedded_alpha(_im)
        if alpha is None:
            alpha = cutout.harden(seg.mask(rgb_in))
        if a.crop_box:
            box = [float(v) for v in a.crop_box.split(',')]
            rgb_in, alpha = pipeline.apply_crop_box(rgb_in, alpha, box)
            alpha = cutout.harden(seg.mask(rgb_in))
        rgb, alpha = cutout.prepare(rgb_in, seg, crop=not a.no_crop, out_size=512, alpha=alpha)
        Image.fromarray(rgb).save(os.path.join(d, 'input_prepared.png'))
        Image.fromarray((alpha * 255).astype(np.uint8)).save(os.path.join(d, 'mask.png'))
        t1 = time.time()
        print('prep done', round(t1 - t0, 1), flush=True)
        model = pipeline.load_model(weights=a.weights, dtype=a.dtype)
        t2 = time.time()
        print('model loaded', round(t2 - t1, 1), flush=True)
        import torch
        cond = cutout.composite_gray(rgb, alpha)
        dt = getattr(model, '_mv_dtype', torch.float32)
        print('running recon', flush=True)
        scene = model([torch.from_numpy(cond.astype(np.float32)).to(dt)], device='cpu')
        t3 = time.time()
        print('recon done', round(t3 - t2, 1), flush=True)
        torch.save(scene[0].float(), os.path.join(d, 'scene.pt'))
        print('RESULT ' + json.dumps({'stage': 'recon', 'tag': tag, 'prep_s': round(t1 - t0, 1),
                                      'load_s': round(t2 - t1, 1), 'recon_s': round(t3 - t2, 1),
                                      'total_s': round(time.time() - t0, 1),
                                      'rss_mb': pipeline.peak_rss_mb()}))
        return

    if a.stage == 'mesh':
        tag = a.args[0]
        d = os.path.join(OUT, tag)
        import torch, trimesh, texture
        rgb = np.asarray(Image.open(os.path.join(d, 'input_prepared.png')).convert('RGB'), np.uint8)
        alpha = np.asarray(Image.open(os.path.join(d, 'mask.png')), np.float32) / 255.0
        t1 = time.time()
        model = pipeline.load_model(weights=a.weights, dtype=a.dtype)
        t2 = time.time()
        print('model loaded', round(t2 - t1, 1), flush=True)
        scene = torch.load(os.path.join(d, 'scene.pt'), weights_only=True)
        print('scene loaded', tuple(scene.shape), flush=True)
        pos, faces, backend = pipeline.extract_mesh(model, scene, resolution=a.mc, slab=8)
        t3 = time.time()
        print('extract ok', len(pos), flush=True)
        mesh = trimesh.Trimesh(vertices=pos, faces=faces, process=True, validate=True)
        # colour the final vertex list: trimesh may merge or drop vertices on validate
        vcol = pipeline.vertex_colors(model, scene, np.asarray(mesh.vertices))
        print('vcol ok', len(vcol), len(mesh.vertices), flush=True)
        import symmetry
        mesh, sym = symmetry.apply(mesh, alpha, mode=a.symmetry)
        print('symmetry', sym, flush=True)
        if sym.get('symmetry'):
            vcol = pipeline.vertex_colors(model, scene, np.asarray(mesh.vertices))
        t4 = time.time()
        use = vcol
        cov = None
        if not a.no_project:
            mesh.vertex_normals
            pc, ok = pipeline.project_photo_colors(np.asarray(mesh.vertices), np.asarray(mesh.vertex_normals), rgb)
            use = vcol.copy(); use[ok] = pc[ok]; cov = round(float(ok.mean()), 3)
        t5 = time.time()
        name = tag
        glb = os.path.join(d, f'{name}_mc{a.mc}.glb')
        if a.texture:
            uvs, tfaces, vmap = texture.unwrap(mesh.vertices, mesh.faces)
            tex, _c = texture.bake_vertex_colors(uvs, tfaces, use[vmap], res=a.texture)
            tm = trimesh.Trimesh(vertices=np.asarray(mesh.vertices)[vmap], faces=tfaces, process=False)
            tm.visual = trimesh.visual.TextureVisuals(uv=uvs, image=Image.fromarray(tex))
            tm.export(glb)
            Image.fromarray(tex).save(os.path.join(d, f'tex{a.texture}.png'))
        else:
            mesh.visual = trimesh.visual.ColorVisuals(vertex_colors=use)
            mesh.export(glb)
        t6 = time.time()
        r = render.render(np.asarray(mesh.vertices), np.asarray(mesh.faces), use, size=512, azimuth=0, elevation=0)
        iou = metrics.silhouette_agreement(r['mask'], alpha)
        rmse = metrics.color_rmse(r['rgb'], cutout.composite_gray(rgb, alpha), r['mask'])
        prev = render.grid([render.render(np.asarray(mesh.vertices), np.asarray(mesh.faces), use,
                                          size=320, azimuth=az, elevation=12)['rgb'] for az in (0, 90, 180, 270)], cols=4)
        render.save_png(prev, os.path.join(d, f'preview_mc{a.mc}.png'))
        t7 = time.time()
        st = metrics.mesh_stats(mesh)
        print('RESULT ' + json.dumps({'stage': 'mesh', 'tag': tag, 'mc': a.mc, 'backend': backend,
                                      'faces': st['faces'], 'vertices': st['vertices'],
                                      'watertight': st['watertight'], 'bbox': [round(float(x), 3) for x in mesh.extents],
                                      'iou': round(iou, 4), 'color_rmse': round(rmse, 4),
                                      'project_cov': cov, 'symmetry': sym,
                                      't_load': round(t2 - t1, 1), 't_mesh': round(t3 - t2, 1),
                                      't_color': round(t4 - t3, 1), 't_project': round(t5 - t4, 1),
                                      't_texture': round(t6 - t5, 1), 't_metrics': round(t7 - t6, 1),
                                      'total_s': round(time.time() - t0, 1), 'rss_mb': pipeline.peak_rss_mb()}))
        return


if __name__ == '__main__':
    main()
