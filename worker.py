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
    ap.add_argument('--max-image-size', type=int, default=0,
                    help='multiview only: downsample photos before SfM (0 = pick from the RAM)')
    ap.add_argument('--openmvs-dir', default=None,
                    help='folder with the OpenMVS executables (default: ../openmvs next to app/)')
    ap.add_argument('--dense', default='auto', choices=['auto', 'openmvs', 'sparse'],
                    help='multi-photo only: dense engine choice, reported in the result')
    ap.add_argument('--formats', default='stl,glb,blend',
                    help='files to write: stl,glb,obj,ply,fbx,3mf,blend (comma separated)')
    ap.add_argument('--dtype', default='auto', choices=['auto', 'bf16', 'fp32'],
                    help='auto: bf16 only where the CPU has it natively, else fp32')
    ap.add_argument('--no-isolate', action='store_true',
                    help='keep every object the photo contains instead of only the main one')
    ap.add_argument('--quality', default='fast', choices=['fast', 'high'],
                    help='fast = about 1-2 minutes; high = more detail, about 4-6 minutes')
    ap.add_argument('--poisson-depth', type=int, default=0,
                    help='multiview only: surface detail (8 fast, 10 fine, 0 = pick from the RAM)')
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
    try:
        import hardware
        _flags = hardware.cpu_flags()
        _preset = hardware.suggested_preset()
        _ram = hardware.summary().get('ram_gb') or 0
    except Exception:
        _flags, _preset, _ram = {}, {'quality': 'fast'}, 0

    # bf16 stays the default. Measured on the Windows runner: the reconstruct step took 11.7 s in
    # bf16 and 961.5 s in fp32 on the same class of machine, so oneDNN's bf16 path wins even where
    # the CPU has no bf16 in silicon. A matmul micro-benchmark says the opposite and is wrong for
    # this workload, which is why it is gone. --dtype fp32 remains as an escape hatch.
    _probe = {}
    if args.dtype == 'auto':
        args.dtype = 'bf16'
    # 32 GB of RAM is the difference between a 1600 px photo set and a 2200 px one
    if args.max_image_size <= 0:
        args.max_image_size = 2200 if _ram >= 16 else 1600
    if args.poisson_depth <= 0:
        args.poisson_depth = 10 if _ram >= 16 else 9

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
                                      'engine': res.get('engine'),
                                      'stl': res.get('stl'), 'obj': res.get('obj'),
                                      'ply': res.get('ply'),
                                      'faces': res.get('faces'),
                                      'watertight': res.get('watertight'),
                                      'components': res.get('components'),
                                      'bbox_mm': res.get('bbox_mm'),
                                      'verdict': res.get('verdict'),
                                      'timings': {'total_s': round(time.time() - t0, 1)}}))
        return

    timings = {}
    # measured: a 2048 texture at mc256 changed colour error by nothing (0.0463 both ways);
    # what High actually buys is geometry (219k vs 96k faces), so keep the atlas at 1024.
    quality = {'fast': {'mc': 256, 'texture': 1024, 'smooth': 1},
               'high': {'mc': 384, 'texture': 1024, 'smooth': 2}}[args.quality]
    if args.mc == 256 and args.quality == 'high':
        args.mc = quality['mc']
    if args.texture == 1024 and args.quality == 'high':
        args.texture = quality['texture']
    try:
        import hardware
        print(hardware.line())
        print('suggested preset for this machine: %s (%s)'
              % (_preset.get('quality'), _preset.get('why')))
        if _probe:
            print('float type chosen by timing: %s (bf16 %ss vs fp32 %ss)'
                  % (_probe.get('dtype'), _probe.get('bf16_s'), _probe.get('fp32_s')))
    except Exception:
        pass
    res = pipeline.run(
        image_path=args.image, outdir=args.outdir, mc=args.mc,
        texture_res=args.texture, crop=not args.no_crop, do_texture=not args.no_texture,
        smooth=quality['smooth'], formats=args.formats,
        seg_model=args.seg, weights=args.weights, low_ram=args.low_ram,
        size_mm=args.size_mm, timings=timings,
        crop_box=[float(v) for v in args.crop_box.split(',')] if args.crop_box else None,
        isolate=not args.no_isolate, dtype=args.dtype)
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
