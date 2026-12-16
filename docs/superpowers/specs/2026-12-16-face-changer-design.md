# Face Changer: design (2026-12-16)

## Intent
A Windows 11 desktop app. The user uploads one photo of a character; the webcam drives
that head (face + hair) live, following left/right turns, eyes and lips. Free, runs locally.

## Goals / non-goals
- Goals: face and hair from the photo, live, follows head turns, free, one photo.
- Not needed: body, the user's background, virtual camera, recording, voice.
- Anti-goals: paid services; sending webcam video off the PC.

## Constraints
RTX 4050 Laptop 6 GB, 16 GB RAM, i5-13420H, Python 3.12 installed.

## Approaches
| Approach | Trade-off | Verdict |
|---|---|---|
| Portrait animation (FasterLivePortrait) | hair comes from photo; large turns warp | **chosen** |
| Face swap (Deep-Live-Cam) | keeps the user's own hair | fails "hair too" |
| Trained head model (DeepFaceLab + DeepFaceLive) | best angles; thousands of frames, days of training, unmaintained | too heavy |
| Cloud (Decart Lucy) | paid; video leaves the PC | fails "free" |

## Engine
FasterLivePortrait Windows package `FasterLivePortrait-windows-20241228.zip` (9.35 GB, from
`huggingface.co/warmshao/FasterLivePortrait-windows`). It uses its own bundled environment, so
the system Python 3.12 is left alone. TensorRT config first, ONNX config as fallback.

## Step 0: spike (before any app code)
Run the package's webcam mode with a test photo. Record FPS, and how the image holds up at
about 15, 30 and 45 degrees left and right. Go on only if the user likes what they see.

## App (after the spike)
A thin window over the engine:
- pick photo, start / stop, live preview
- turn-strength slider, so large turns soften instead of tearing
- photo preparation: find the face, crop square with room for all the hair, resize to the
  engine's input size; warn if the face is small (under 256 px), eyes closed, mouth open,
  or the head turned more than about 10 degrees

Flow: webcam -> engine (driven by the prepared photo) -> preview window.

Files: `app/main.py` (window), `app/photo.py` (preparation), `app/engine.py` (wrapper around
FasterLivePortrait), `engine/` (unzipped package), `characters/`, `tests/test_photo.py`.
UI toolkit is the builder's call: whatever runs inside the package's environment (PySide6
preferred).

## Best input photo
Front facing, mouth closed, eyes open, even light, plain background, all hair in frame,
face at least 512 px wide, no glasses or hand over the face.

## Known limits
- Output keeps the photo's background and shoulders.
- Turns beyond roughly 30-45 degrees are expected to distort; the spike gives real numbers.
- FPS on this laptop is unmeasured (the published 30+ FPS is on an RTX 3090).
- Code is MIT; bundled face detection models have their own licences. Personal use only
  until checked.
- Photos of real people: private use; do not present the output as that person.

## Change after the first live test (2026-12-16)
The user wants their own live video (body, clothes, background) with only the face changed to
the character, following their lips, eyes and head. This replaces the portrait-animation engine
above; the Approaches verdict and Engine section no longer apply.

- Engine: face swap (InsightFace `inswapper_128` + buffalo_l detection and recognition), run in the
  package's existing environment (insightface 0.7.3, onnxruntime CUDA). Nothing new installed.
- Known limit: hair, ears and jaw outline stay the user's own. Character hair is wanted but is
  not in this version; revisit after the user sees the face swap.
- Known limit: the swapped face is 128 px, so it looks soft close to the camera.
- Model licences are non-commercial: personal use only.
