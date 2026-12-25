"""Command-line entry point: one photo -> GLB / OBJ / STL.

    python worker.py photo.jpg out_dir [--mc 256] [--texture 1024] [--no-crop]
                     [--seg u2net|silueta] [--weights model.ckpt] [--low-ram]

Prints one JSON line prefixed RESULT with timings and mesh stats, or ERROR.
"""
import argparse, json, os, sys, time


def main():
    if '--version' in sys.argv:
        from version import VERSION
        print(f'MORVEX {VERSION}')
        return
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('outdir')
    ap.add_argument('--mc', type=int, default=256)
    ap.add_argument('--texture', type=int, default=1024)
    ap.add_argument('--no-crop', action='store_true')
    ap.add_argument('--no-texture', action='store_true')
    ap.add_argument('--seg', default='u2net')
    ap.add_argument('--weights', default=None)
    ap.add_argument('--low-ram', action='store_true')
    ap.add_argument('--size-mm', type=float, default=100.0)
    ap.add_argument('--version', action='store_true')
    ap.add_argument('--multiview', action='store_true',
                    help='treat the positional args as several photos of one object')
    ap.add_argument('--crop-box', default=None,
                    help='x0,y0,x1,y1 as 0-1 fractions: the object the user picked')
    ap.add_argument('--max-image-size', type=int, default=1600,
                    help='multiview only: downsample photos before SfM')
    ap.add_argument('--openmvs-dir', default=None,
                    help='folder with the OpenMVS executables (default: ../openmvs next to app/)')
    ap.add_argument('--dense', default='auto', choices=['auto', 'openmvs', 'sparse'],
                    help='multi-photo only: dense engine choice, reported in the result')
    ap.add_argument('--poisson-depth', type=int, default=9,
                    help='multiview only: surface detail (8 fast, 10 fine)')
    ap.add_argument('--provider', default='local', choices=['local', 'tripo'],
                    help='local = offline CPU pipeline; tripo = online API, needs your key')
    ap.add_argument('--tripo-model', default=None,
                    help='tripo only: model version, default is the current flagship')
    args = ap.parse_args()
    from version import VERSION
    if args.version:
        print(f'MORVEX {VERSION}')
        return

    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, here)
    import numpy as np
    from PIL import Image
    import pipeline

    t0 = time.time()
    if args.provider == 'tripo':
        # The online path. Same inputs, same outputs, a different engine, and it costs
        # money per model, so the result always says which engine made the file.
        import tripo
        photos = args.image.split(',')
        try:
            if args.multiview or len(photos) > 1:
                res = tripo.generate_multiview(
                    photos, args.outdir, model=args.tripo_model or tripo.DEFAULT_MODEL,
                    log=print)
            else:
                res = tripo.generate_single(
                    photos[0], args.outdir, model=args.tripo_model or tripo.DEFAULT_MODEL,
                    log=print)
        except tripo.TripoError as e:
            print('ERROR ' + str(e))
            sys.exit(2)
        res['timings'] = {'total_s': round(time.time() - t0, 1)}
        print('RESULT ' + json.dumps(res))
        return
    if args.multiview or ',' in args.image:
        # several photos of one object: measured photogrammetry, not a guess
        import multiview
        photos = args.image.split(',')
        if len(photos) < 8:
            print('WARNING: ' + str(len(photos)) + ' photos is usually too few to fuse. '
                  'Photogrammetry wants 20-30 overlapping photos around the object.', file=sys.stderr)
        ov = args.openmvs_dir or os.environ.get('MORVEX_OPENMVS') or os.path.join(
            os.path.dirname(here), 'openmvs')
        res = multiview.reconstruct(photos, args.outdir,
                                    max_image_size=args.max_image_size,
                                    poisson_depth=args.poisson_depth,
                                    openmvs_dir=ov, dense=args.dense)
        print('RESULT ' + json.dumps({'mode': 'multiview', 'views': res['views'],
                                      'provider': 'local',
                                      'engine': res.get('engine'),
                                      'stl': res.get('stl'), 'obj': res.get('obj'),
                                      'ply': res.get('ply'),
                                      'timings': {'total_s': round(time.time() - t0, 1)}}))
        return

    timings = {}
    res = pipeline.run(
        image_path=args.image, outdir=args.outdir, mc=args.mc,
        texture_res=args.texture, crop=not args.no_crop, do_texture=not args.no_texture,
        seg_model=args.seg, weights=args.weights, low_ram=args.low_ram,
        size_mm=args.size_mm, timings=timings,
        crop_box=[float(v) for v in args.crop_box.split(',')] if args.crop_box else None)
    res['timings'] = timings
    res['timings']['total_s'] = round(time.time() - t0, 1)
    print('RESULT ' + json.dumps(res))


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        import traceback
        traceback.print_exc()
        print('ERROR ' + repr(e))
        sys.exit(1)
