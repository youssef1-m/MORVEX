# MORVEX - photo to 3D, offline, on your own machine

One photo in, a 3D mesh out: `.glb` (colour), `.obj`, and a print-ready `.stl`.
Everything runs locally on the CPU. No account, no API, no internet after setup.

---

## What it actually does

Pipeline (`pipeline.py`):

1. **Cutout** - full U2Net (`u2net.onnx`) removes the background. Silueta (the small model) is kept as a fallback for weak machines.
2. **Crop to subject** - the alpha mask is cropped to its bounding box, squared with a margin, and padded to 512 px. This is what makes a cluttered desk photo usable at all.
3. **Reconstruction** - TripoSR (MIT, Stability AI + Tripo AI) turns the single image into a triplane field.
4. **Meshing** - marching cubes over the density field, evaluated in slabs so a 2 GB machine can still run it.
5. **Colour** - two passes: the model's own vertex colour, then a photo-projected pass that colours the camera-facing part straight from the input pixels.
6. **Texture** - xatlas UV unwrap and a real texture map baked into the GLB, so colour is a texture and not only per-vertex data.
7. **Scoring** - every run renders the result from the input viewpoint and reports **silhouette IoU** and **colour RMSE** against the prepared photo, so "better" is measured, not claimed.

## Honest limits (read this first)

A single image on a CPU cannot reproduce an object exactly. That is a ceiling of the method, not a bug that a settings tweak removes.

- Works: simple, matte, well-lit objects that fill the frame - mug, vase, chair, shoe, simple toy, a figurine with a simple silhouette.
- Does not work: detailed figurines (faces, hair, joints, straps), glossy or transparent plastic, busy backgrounds (crop first, but it is still a guess), thin parts.
- It cannot recover what the photo does not show: back side, hollow interiors, text or engraving.
- Meshes are usually watertight but not always print-clean; expect to repair in a slicer.
- Higher mesh resolution gives a smoother surface and more triangles. It does **not** invent detail that the network never saw.

## Requirements

- Python 3.10+, CPU only. No GPU needed. No admin rights needed for the portable bundle.
- About 2.5 GB disk for weights, 2 GB RAM minimum (tested on 1 CPU core / 2 GB).
- Measured on 1 core / 2 GB: image prep 1.4 s, reconstruction 19.7 s (bf16), 256-resolution mesh extraction 30 s. Slower machines take proportionally longer.

## Measured on this machine (1 CPU core, 2 GB RAM)

Chair photo, full pipeline including texture:

| setting | faces | silhouette IoU | colour RMSE | time |
| --- | --- | --- | --- | --- |
| 160 res | 39,544 | 0.852 | 0.0875 | 16 s |
| 256 res | 102,752 | 0.845 | 0.0841 | 41 s |

Higher resolution here did **not** raise the silhouette score; it added triangles and a smoother surface. That is the honest answer to "does more resolution mean more detail": mostly no.

Before the axis fix in `torchmcubes_shim.py` the same chair scored IoU 0.471 / RMSE 0.189, because every mesh came out transposed. If you port this code, keep that shim's axis order.

## Model weights are NOT in this repo

They are 2 GB of binaries, so they live outside git:

```
python download_weights.py weights
```

That fetches `model.ckpt` (1.7 GB), `config.yaml`, `u2net.onnx`, `silueta.onnx`, and the DINO config. Then convert once to bf16 (half the RAM, much faster on CPU):

```
python -c "import torch; c=torch.load('weights/model.ckpt',map_location='cpu',mmap=True); torch.save({k:(v.to(torch.bfloat16) if torch.is_floating_point(v) else v) for k,v in c.items()},'weights/model_bf16.ckpt')"
```

## Run

```
python worker.py photo.jpg out_dir --mc 256 --texture 1024 --weights weights/model_bf16.ckpt
```

Stage-wise, for slow machines (each step in its own process, state on disk):

```
python stage.py recon photo.jpg mytag --weights weights/model_bf16.ckpt
python stage.py mesh  mytag --mc 256 --texture 1024 --weights weights/model_bf16.ckpt
```

GUI: `python gui.py` (Tk window: choose photo, Convert, output folder opens).

Environment variables: `TRIPOSR_REPO` (path to a TripoSR checkout), `TRIPOSR_DIR` / `MORVEX_MODELS` (weights folder), `MORVEX_SHIM` (folder holding `torchmcubes.py`; copy `torchmcubes_shim.py` there when the real torchmcubes is not installed, which is the normal case because it has no PyPI wheel).

xatlas is imported only when you ask for it (`texture.unwrap(..., method='xatlas')`); it segfaults on some CPU builds, so the default is the numpy cylindrical unwrap.

## Memory notes

`load_model()` memory-maps the checkpoint, builds the module skeleton on the `meta` device and assigns the weights in, so a 1.7 GB file is never duplicated in RAM. Inference runs in bf16 (CPU bf16 is far faster than fp16 here); the decoder is cast back to fp32 because `grid_sample` has no bf16 CPU kernel.

## Credits

TripoSR (Stability AI / Tripo AI, MIT), U2Net and Silueta (rembg, MIT), xatlas, trimesh. This repo is the app around them plus the measurement harness.

---

# مورفيكس - صورة واحدة تبقى موديل 3D، على جهازك وبدون نت

بتاخد صورة واحدة وتطلعلك موديل 3D: ملف `.glb` بالألوان، و`.obj`، و`.stl` جاهز للطباعة. كل حاجة بتشتغل على المعالج عندك، بدون حساب وبدون إنترنت بعد التحميل الأول.

## بيعمل إيه

1. **فصل الخلفية** بموديل U2Net الكامل (وفيه نسخة صغيرة أسرع للأجهزة الضعيفة).
2. **قص الموضوع**: بيتقص على حدود الجسم نفسه وبعدين يتكبّر لمربع 512 بكسل. ده اللي بيخلي صورة فيها زحمة تشتغل.
3. **إعادة البناء** بموديل TripoSR (مفتوح المصدر، رخصة MIT).
4. **بناء الشبكة** (marching cubes) على دفعات عشان يشتغل على جهاز ذاكرته 2 جيجا.
5. **اللون**: لون الموديل نفسه، وبعده لون مسحوب من الصورة الأصلية على الجزء اللي بيقابل الكاميرا.
6. **خريطة لون حقيقية (Texture)** بملف GLB، مش لون على الرؤوس بس.
7. **قياس**: كل تشغيل بيقارن الناتج بالصورة ويطلع رقمين: تطابق الصورة الظلية (IoU) وخطأ اللون (RMSE). يعني التحسّن بيتقاس بالأرقام مش بالكلام.

## الحقيقة اللي لازم تعرفها الأول

صورة واحدة على المعالج مستحيل تطلع نسخة مطابقة 100%. ده سقف الطريقة نفسها، مش عيب في الإعدادات.

- بيشتغل كويس مع: حاجات بسيطة، مطفية، إضاءتها كويسة، ومليانة الصورة - كوباية، فازة، شير، جزمة، لعبة شكلها بسيط.
- مش بيشتغل مع: مجسمات فيها تفاصيل كتير (وش، شعر، مفاصل)، بلاستيك لامع أو شفاف، خلفيات مليانة حاجات، الأجزاء الرفيعة.
- مش بيخترع اللي الصورة مش واريه: الضهر، التجاويف، الكتابة أو النقش.
- الشبكة غالبًا مقفولة (watertight) بس مش دايمًا جاهزة للطباعة من غير إصلاح في برنامج التقطيع.
- زيادة دقة الشبكة بتدي سطح أنعم ومثلثات أكتر، لكن مش بتضيف تفاصيل الموديل مشافهاش.

## الأوزان مش موجودة في الريبو

حجمها 2 جيجا، فبتنزلها لوحدها:

```
python download_weights.py weights
```

وبعدها حوّلها مرة واحدة لـ bf16 (نص الذاكرة وأسرع بكتير على المعالج) بالأمر الموجود فوق.

## التشغيل

```
python worker.py photo.jpg out_dir --mc 256 --texture 1024 --weights weights/model_bf16.ckpt
```

أو خطوة خطوة على الأجهزة البطيئة:

```
python stage.py recon photo.jpg mytag --weights weights/model_bf16.ckpt
python stage.py mesh  mytag --mc 256 --texture 1024 --weights weights/model_bf16.ckpt
```

الواجهة: `python gui.py` - تختار الصورة، تدوس Convert، يفتحلك مجلد الناتج.

## أرقام مقاسة

على معالج واحد وذاكرته 2 جيجا: تجهيز الصورة 1.4 ثانية، إعادة البناء 19.7 ثانية، بناء الشبكة بدقة 256 حوالي 30 ثانية.
