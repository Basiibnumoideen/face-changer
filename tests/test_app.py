"""Drive the real window with the sample video instead of the camera. Needs the graphics card.

Works on a copy of characters/, never the real one. Screenshots go to models/shots/.
"""
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import main  # noqa: E402
import swap  # noqa: E402
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

SHOTS = ROOT / "models/shots"


class Video:
    """The sample video on a loop, or plain grey to stand for 'nobody there'."""
    blank = False

    def __init__(self):
        self.video = cv2.VideoCapture(str(swap.SAMPLE))

    def read(self):
        time.sleep(0.01)
        if Video.blank:
            return True, np.full((720, 1280, 3), 90, np.uint8)
        ok, frame = self.video.read()
        if not ok:
            self.video.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = self.video.read()
        return ok, frame

    def release(self):
        self.video.release()


def wait(until, seconds=90):
    end = time.time() + seconds
    while not until():
        assert time.time() < end, "timed out"
        QApplication.processEvents()
        time.sleep(0.02)


def pause(seconds):
    end = time.time() + seconds
    wait(lambda: time.time() > end)


def shot(window, name):
    pause(0.4)
    window.grab().save(str(SHOTS / f"{name}.png"))


temp = Path(tempfile.mkdtemp())
shutil.copytree(swap.CHARACTERS, temp / "characters")
swap.CHARACTERS = temp / "characters"
swap.open_camera = Video
SHOTS.mkdir(parents=True, exist_ok=True)
app = QApplication([])
app.setStyle("Fusion")
app.setStyleSheet(main.STYLE)
seen = main.SEEN.exists()
if seen:
    main.SEEN.unlink()  # so the first-run guide shows
window = main.Window()
window.show()
window.loader.start()
shot(window, "1-loading")
wait(lambda: window.start.isEnabled())
names = list(window.cards)
assert len(names) >= 2 and window.selected == names[0]
assert window.screen.badge.startswith("Face Changer")
wait(lambda: window.guide is not None and window.guide.isVisible(), 5)  # shown by itself the first time
shot(window.guide, "1a-guide")
window.guide.accept()
pause(0.3)
assert main.SEEN.exists()
shot(window, "2-ready")

window.toggle()
wait(lambda: window.screen.image is not None)
pause(3)
shot(window, "3-live")
print("badge:", window.screen.badge)
assert window.screen.badge.startswith("Live")
window.select(names[1])  # switch while live
pause(2)
assert window.camera and window.screen.image is not None and window.selected == names[1]
shot(window, "4-switched")
assert "Face Changer" not in window.screen.badge, "the name must not show while the camera runs"
assert window.start.property("role") == "stop"

# the pill hides and shows the faces and the buttons together
assert window.strip.isVisible() and window.start.isVisible()
window.pill.click()
pause(0.3)
assert not window.dock.isVisible() and not window.strip.isVisible() and not window.start.isVisible()
assert window.pill.isVisible() and window.full.isVisible()
shot(window, "4-pill-only")
window.pill.click()
pause(0.3)
assert window.strip.isVisible() and window.start.isVisible()

# full screen: only the pill and the corner icon show; the pill brings the faces and buttons back
window.set_fullscreen(True)
pause(1.2)
assert window.isFullScreen() and window.panel.parent() is window.screen
assert not window.dock.isVisible(), "the faces and buttons must be hidden in full screen"
assert window.pill.isVisible() and window.full.isVisible()
corner = window.full.geometry()
assert corner.right() > window.width() - 40 and corner.bottom() > window.height() - 40, "icon is not in the corner"
assert window.panel.geometry().bottom() < window.screen.height()
shot(window, "4a-fullscreen")
window.pill.click()
pause(0.5)
assert window.dock.isVisible() and window.strip.isVisible()
assert window.panel.geometry().right() < corner.left(), "the dock must not cover the corner icon"
shot(window, "4c-fullscreen-faces")
window.pill.click()
pause(0.4)
assert not window.dock.isVisible()
window.toggle_fullscreen()
pause(1)
assert not window.isFullScreen() and window.panel.parent() is window and window.panel.isVisible()
assert window.strip.isVisible() and window.start.isVisible(), "they were on before full screen, so they come back"
shot(window, "4d-windowed-again")

Video.blank = True
wait(lambda: window.screen.warning, 10)
shot(window, "5-no-face")
Video.blank = False
wait(lambda: not window.screen.warning, 10)
window.toggle()
assert window.camera is None and window.screen.image is None and window.start.property("role") == "go"
assert window.screen.badge.startswith("Face Changer")

# add, rename and remove, with the dialogs answered automatically
QMessageBox.information = QMessageBox.warning = staticmethod(lambda *args: print("dialog:", args[2]))
window.save("Temp", [str(window.engine.characters()[names[0]][0])])
assert window.selected == "Temp" and window.source is not None
main.QInputDialog.getText = staticmethod(lambda *args, **kwargs: ("Renamed", True))
window.rename()
assert window.selected == "Renamed" and "Temp" not in window.cards
window.confirm = lambda question: True
window.remove()
assert "Renamed" not in window.cards and not (swap.CHARACTERS / "Renamed").exists()

for name in list(window.cards):
    window.remove(name)
assert window.selected is None and window.source is None
window.toggle()  # nothing to swap with: must not start the camera
assert window.camera is None
shot(window, "6-empty")
window.close()
shutil.rmtree(temp, ignore_errors=True)
if not seen:
    main.SEEN.unlink()  # leave it as found
print("app test passed")
