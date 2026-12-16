# Face Changer

A Windows desktop app that puts a character's face on your live webcam video. It runs on your own
computer and is free. Only the face changes: your hair, body and background stay.

## What you need

- Windows 11 (64-bit)
- An NVIDIA graphics card with 6 GB or more and a recent driver (built on an RTX 4050 laptop)
- A webcam, and about 8 GB of free disk space
- [Python 3.10](https://www.python.org/downloads/release/python-31011/) (64-bit)
- [Microsoft C++ Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/),
  "Desktop development with C++" (needed to install `insightface`)

## Install

These steps have not yet been tried on a clean computer. Open PowerShell in the project folder.

1. Make a private Python environment:

```powershell
py -3.10 -m venv .venv
```

2. Install PyTorch with graphics card support (about 2.5 GB):

```powershell
.venv\Scripts\pip install torch==2.4.1 --index-url https://download.pytorch.org/whl/cu121
```

3. Install the rest:

```powershell
.venv\Scripts\pip install -r requirements.txt
```

4. Get the face swap model, `inswapper_128.onnx` (about 530 MB), and put it in a folder called
   `models`. InsightFace no longer links to it directly, so choose a source you trust and check the
   file. This must print `e4a3f08c753cb72d04e10aa0f7dbe3deebbf39567d4ead6dce08e98aa49e16af`:

```powershell
(Get-FileHash models\inswapper_128.onnx).Hash.ToLower()
```

5. Double-click `Face Changer.bat`. The first start downloads the face finding models (about
   280 MB) into `models`.

## Use

1. Click **Add character** and choose clear photos of one person, or drag photos onto the window.
2. Click a face, then press **Start camera** (or the Space bar).

Good photos are sharp, look straight at the camera and show one person with nothing covering the
face. The face should be at least 120 pixels wide. Three to five photos work better than one.

## Use it responsibly

- Do not use it to pretend to be a real person, or to mislead anyone.
- If the app loses your face, the video shows your real face.
- The face models are from [InsightFace](https://github.com/deepinsight/insightface) and are for
  **non-commercial research use only**. They are not included in this repository.

## Project layout

- `app/main.py` - the window
- `app/swap.py` - the face swap
- `tests/` - `test_characters.py` needs no graphics card. `test_app.py` and `python app/swap.py --test`
  also need the sample video from the FasterLivePortrait package, which is not included.
