# Face Changer

A Windows desktop app that puts a character's face on your live webcam video. It runs on your own
computer and is free. Only the face changes: your hair, body and background stay.

## What you need

- Windows 11 (64-bit)
- An NVIDIA graphics card and a driver from late 2022 or later. It was built and tested on an RTX 4050
  laptop (6 GB). Cards with less memory get a lighter setting; that is not tested.
- A webcam, internet for the first install, and about 9 GB of free disk space
- Close games while you use it: they share the graphics card and slow the video down

## Install

1. Open [release/FaceChanger-Setup.exe](release/FaceChanger-Setup.exe) on GitHub and click the
   **Download raw file** button.
2. Your browser may say the file "isn't commonly downloaded". Choose **...** > **Keep**, then
   **Show more** > **Keep anyway**.
3. Double-click the file. The installer is not code-signed, so Windows may warn you: click
   **More info**, then **Run anyway**.
4. Follow the pages: read and accept the agreement, choose the folder and the shortcuts, then
   **Install**. About 4 GB (Python, PyTorch and the face models) is downloaded; the time depends on
   your internet speed. The bar fills as the downloads finish, and the seven starter characters
   come with the installer.

It needs no administrator rights and uses about 6.5 GB in
the folder you choose (by default `%LOCALAPPDATA%\Programs\FaceChanger`).

**To update**, download the newest `FaceChanger-Setup.exe` and run it again. It installs over the old
version and keeps your characters.

**To share it**, send a friend that one file. Setup downloads the AI models from their original
sources, and the starter characters are inside the installer.

**If setup stops**, check your internet connection and run the installer again; it keeps what has
finished downloading. The reason is written in `install.log` in the folder above.

**To remove it**, use Windows Settings > Apps > Face Changer. Your characters and their photos are
kept in the `characters` folder; delete it yourself if you no longer want them.

## Run from source

For developers. These steps have not been tried on a clean computer. They also need
[Python 3.10](https://www.python.org/downloads/release/python-31011/) and
[Microsoft C++ Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/)
("Desktop development with C++", for `insightface`). Open PowerShell in the project folder.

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

## Build the installer

You need a working environment, [Inno Setup 6](https://jrsoftware.org/isinfo.php) and
[uv.exe](https://github.com/astral-sh/uv/releases). This writes
`installer\build\out\FaceChanger-Setup.exe`:

```powershell
powershell -ExecutionPolicy Bypass -File installer\build.ps1 -Python .venv\Scripts\python.exe -Uv C:\path\to\uv.exe -Iscc "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
```

## Use

The window is the video, with a row of faces under it and a few round buttons.

- Click a face, then press the camera button (or the Space bar). Press it again to stop.
- **+** adds a character: choose clear photos of one person, or drag photos onto the window.
  **?** shows a short guide, which also opens the first time you start the app.
- Right-click a face to add photos, rename it or remove it.
- The small arrow above the faces hides or shows them.
- **F11**, a double-click on the video, or the corner button at the bottom right makes it full screen.
  In full screen the faces are hidden (the arrow brings them back) and the buttons slide away when
  the mouse is still. **Esc** leaves full screen.

Good photos are sharp, look straight at the camera and show one person with nothing covering the
face. The face should be at least 120 pixels wide. Three to five photos work better than one.

## Other graphics cards

Every card uses the same models, so the picture quality is the same; only the speed changes with
the card (the corner of the video shows the frames a second). Setup checks the card and driver
first and says what is wrong before it downloads anything. It needs an NVIDIA card with a driver
from late 2022 or later. RTX 50 cards are not supported yet.

## Use it responsibly

- Do not use it to pretend to be a real person, or to mislead anyone.
- If the app loses your face, the video shows your real face.
- The face models are from [InsightFace](https://github.com/deepinsight/insightface) and are for
  **non-commercial research use only**. They are not included in this repository.

## Project layout

- `app/main.py` - the window
- `app/swap.py` - the face swap
- `installer/` - builds `FaceChanger-Setup.exe`
- `tests/` - `test_characters.py` needs no graphics card. `test_app.py` and `python app/swap.py --test`
  also need the sample video from the FasterLivePortrait package, which is not included.
