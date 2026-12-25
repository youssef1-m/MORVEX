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
    ap.add_argument('--crop-box', default=None,
                    help='x0,y0,x1,y1 as 0-1 fractions: the object the user picked')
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
