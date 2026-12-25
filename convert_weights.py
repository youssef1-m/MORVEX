"""Convert the downloaded fp32 checkpoint to bf16 once.

Half the RAM and, on CPU, far faster than fp32 or fp16. Run it after
download_weights.py:

    python convert_weights.py weights
"""
import os, sys
import torch


def main():
    d = sys.argv[1] if len(sys.argv) > 1 else 'weights'
    src = os.path.join(d, 'model.ckpt')
    dst = os.path.join(d, 'model_bf16.ckpt')
    if not os.path.exists(src):
        raise SystemExit(f'missing {src} - run download_weights.py first')
    ckpt = torch.load(src, map_location='cpu', mmap=True)
    out = {k: (v.to(torch.bfloat16) if torch.is_floating_point(v) else v) for k, v in ckpt.items()}
    torch.save(out, dst)
    print('wrote', dst, round(os.path.getsize(dst) / 1e6), 'MB')


if __name__ == '__main__':
    main()
