"""Download the model weights this app needs (~2 GB). They are not in the repo.

    python download_weights.py [target_dir]     # default: ./weights
"""
import os, sys, urllib.request

FILES = {
    'model.ckpt': 'https://huggingface.co/stabilityai/TripoSR/resolve/main/model.ckpt',
    'config.yaml': 'https://huggingface.co/stabilityai/TripoSR/resolve/main/config.yaml',
    'u2net.onnx': 'https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx',
    'silueta.onnx': 'https://github.com/danielgatis/rembg/releases/download/v0.0.0/silueta.onnx',
    'dino/config.json': 'https://huggingface.co/facebook/dino-vitb16/resolve/main/config.json',
}


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else 'weights'
    os.makedirs(out, exist_ok=True)
    for name, url in FILES.items():
        dst = os.path.join(out, name)
        os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
        if os.path.exists(dst) and os.path.getsize(dst) > 1024:
            print('have', name)
            continue
        print('downloading', name)
        urllib.request.urlretrieve(url, dst)
    print('done ->', os.path.abspath(out))


if __name__ == '__main__':
    main()
