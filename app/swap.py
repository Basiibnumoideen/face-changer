"""Face swap engine: a character's face on your own video. The window is main.py.

swap.py --test   no camera: swap every character onto a sample video, check the face changed, time it
"""
import shutil
import statistics
import sys
import time
from pathlib import Path

import torch  # noqa: F401  imported first: loads the CUDA DLLs onnxruntime needs
import cv2
import numpy as np
from insightface.app import FaceAnalysis
from insightface.app.common import Face
from insightface.model_zoo import get_model

ROOT = Path(__file__).resolve().parent.parent
CHARACTERS = ROOT / "characters"
PHOTOS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
SAMPLE = ROOT / "tests/sample.mp4"  # any short video of one face; not part of the repository
GPU_NAME = ""  # the graphics card in use, set by load()
# how much of the 128px swapped square shows: 0 at the rim, soft edge inwards
MASK = cv2.GaussianBlur(cv2.copyMakeBorder(np.ones((104, 104), np.float32), 12, 12, 12, 12,
                                           cv2.BORDER_CONSTANT), (0, 0), 5)


def providers():
    """Settings that suit this PC's graphics card. The result looks the same on every card; only the speed differs."""
    global GPU_NAME
    if not torch.cuda.is_available():
        raise RuntimeError("No working NVIDIA graphics card was found. Update the NVIDIA driver, then restart the PC.")
    card = torch.cuda.get_device_properties(0)
    GPU_NAME = card.name.replace("NVIDIA ", "").replace("GeForce ", "")
    if card.major < 5:
        raise RuntimeError(f"The graphics card ({card.name}) is too old for Face Changer.")
    # a small card keeps spare memory by not testing every convolution method
    options = {"cudnn_conv_algo_search": "HEURISTIC"} if card.total_memory < 5 * 2**30 else {}
    return [("CUDAExecutionProvider", options), "CPUExecutionProvider"]


def load():
    use = providers()
    analyser = FaceAnalysis(name="buffalo_l", root=str(ROOT / "models"),
                            allowed_modules=["detection", "recognition"], providers=use)
    analyser.prepare(ctx_id=0, det_size=(640, 640))
    swapper = get_model(str(ROOT / "models/inswapper_128.onnx"), providers=use)
    # a silent CPU fallback would run at 1-3 fps
    if swapper.session.get_providers()[0] != "CUDAExecutionProvider":
        raise RuntimeError("The graphics card was not used (CUDA failed to load). Update the NVIDIA driver.")
    return analyser, swapper


def read(path):
    """A photo as an image, or None. imdecode, unlike imread, copes with non-English file names."""
    data = np.fromfile(path, np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_COLOR) if data.size else None


def faces(analyser, image):
    """Every face in a photo, boxes in the photo's own coordinates."""
    found = analyser.get(image)
    if found:
        return found
    # the finder misses a face that fills the whole picture: look again with space round it
    pad = max(image.shape[:2]) // 2
    found = analyser.get(cv2.copyMakeBorder(image, pad, pad, pad, pad, cv2.BORDER_CONSTANT))
    for face in found:
        face.bbox = face.bbox - pad
    return found


def face_in(analyser, path):
    """The largest face in a photo, or None."""
    image = read(path)
    if image is None:
        return None
    return max(faces(analyser, image), default=None,
               key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))


def characters():
    """{name: photos}. One folder per person, so two faces are never mixed."""
    found = {}
    for folder in sorted(CHARACTERS.glob("*")):
        photos = sorted(p for p in folder.glob("*") if p.suffix.lower() in PHOTOS)
        if photos:
            found[folder.name] = photos
    return found


def character(analyser, photos):
    """The face to swap in: the average over the character's photos."""
    faces = [face for path in photos if (face := face_in(analyser, path)) is not None]
    if not faces:
        raise ValueError("No face found in this character's photos.")
    return Face(embedding=np.mean([face.normed_embedding for face in faces], axis=0))


def check_name(name):
    """The name, trimmed, if Windows accepts it as a folder name."""
    name = name.strip()
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"{p}{n}" for p in ("COM", "LPT") for n in range(10))}
    if not name or name.endswith(".") or name.upper() in reserved or any(c in '<>:"/\\|?*' for c in name):
        raise ValueError("Please use a simple name (letters, numbers, spaces).")
    return name


def existing_name(name):
    """The folder already called this, ignoring case as Windows does, or None."""
    return next((p.name for p in CHARACTERS.glob("*") if p.name.casefold() == name.casefold()), None)


def rename_character(old, new):
    new = check_name(new)
    if existing_name(new) not in (None, old):
        raise ValueError(f"There is already a character called {new}.")
    (CHARACTERS / old).rename(CHARACTERS / new)
    return new


def add_character(analyser, name, files):
    """Copy the photos that show a face into characters/<name>/. Returns the name."""
    name = check_name(name)
    name = existing_name(name) or name
    good = [Path(f) for f in files if face_in(analyser, f) is not None]
    if not good:
        raise ValueError("No face found. Choose a clear photo where the face is easy to see.")
    folder = CHARACTERS / name
    folder.mkdir(parents=True, exist_ok=True)
    for source in good:
        target, number = folder / source.name, 1
        while target.exists():
            number += 1
            target = folder / f"{source.stem} ({number}){source.suffix}"
        shutil.copyfile(source, target)
    return name


def swap(analyser, swapper, frame, source):
    # detect only: recognising your own face on every frame is wasted time
    boxes, points = analyser.det_model.detect(frame, input_size=(320, 320), max_num=1)
    if len(boxes) == 0:
        return frame
    fake, to_face = swapper.get(frame, Face(bbox=boxes[0, :4], kps=points[0]), source, paste_back=False)
    return paste(frame, fake, to_face)


def paste(frame, fake, to_face):
    """Blend the swapped square back with a soft edge. The library's own paste is ~10x slower."""
    back = cv2.invertAffineTransform(to_face)
    size = fake.shape[0]
    corners = cv2.transform(np.float32([[[0, 0], [size, 0], [size, size], [0, size]]]), back)[0]
    height, width = frame.shape[:2]
    left, top = np.clip(np.floor(corners.min(axis=0)), 0, (width, height)).astype(int)
    right, bottom = np.clip(np.ceil(corners.max(axis=0)), 0, (width, height)).astype(int)
    result = frame.copy()
    if right <= left or bottom <= top:
        return result
    back[:, 2] -= (left, top)
    area = (int(right - left), int(bottom - top))
    warped = cv2.warpAffine(fake, back, area, borderMode=cv2.BORDER_REPLICATE)
    alpha = cv2.warpAffine(MASK, back, area)
    result[top:bottom, left:right] = cv2.blendLinear(warped, frame[top:bottom, left:right], alpha, 1 - alpha)
    return result


def open_camera():
    camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    camera.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    if not camera.isOpened():
        camera.release()
        raise RuntimeError("No camera found. Close other apps that use it.")
    return camera


def test(analyser, swapper):
    video = cv2.VideoCapture(str(SAMPLE))
    frames = []
    for _ in range(40):
        ok, frame = video.read()
        assert ok, f"cannot read {SAMPLE}"
        frames.append(cv2.resize(frame, (720, 720)))

    for name, photos in characters().items():
        source = character(analyser, photos)
        times = []
        for frame in frames:
            start = time.perf_counter()
            result = swap(analyser, swapper, frame, source)
            times.append(time.perf_counter() - start)

        def likeness(image):
            faces = analyser.get(image)
            assert faces, "no face in test frame"
            return float(faces[0].normed_embedding @ source.normed_embedding)

        before, after = likeness(frames[-1]), likeness(result)
        cv2.imencode(".jpg", np.hstack([frames[-1], result]))[1].tofile(ROOT / f"models/swap_test_{name}.jpg")
        print(f"{name}: likeness before {before:.2f}, after {after:.2f}, "
              f"median {statistics.median(times[5:]) * 1000:.0f} ms per frame")
        assert after > before + 0.2, f"the swap did not change the identity for {name}"


if __name__ == "__main__":
    if "--test" not in sys.argv:
        sys.exit("Open the app with main.py (or 'Face Changer.bat').")
    test(*load())
