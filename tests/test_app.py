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
window = main.Window()
window.show()
window.loader.start()
shot(window, "1-loading")
wait(lambda: window.start.isEnabled())
names = list(window.cards)
assert len(names) >= 2 and window.selected == names[0]
assert window.title.isVisible()
shot(window, "2-ready")

window.toggle()
wait(lambda: window.screen.image is not None)
pause(3)
shot(window, "3-live")
print("status:", window.status.text())
window.select(names[1])  # switch while live
pause(2)
assert window.camera and window.screen.image is not None and window.selected == names[1]
shot(window, "4-switched")
assert not window.title.isVisible(), "the title must not show while the camera runs"

# full screen: video fills the window, the controls float over it and slide away, a mouse move brings them back
window.set_fullscreen(True)
pause(1.2)
assert window.isFullScreen() and window.panel.parent() is window.screen and not window.header.isVisible()
assert window.panel_shown and window.panel.y() < window.screen.height()
shot(window, "4a-fullscreen")
pause(3.5)
assert not window.panel_shown and window.panel.y() >= window.screen.height(), "controls did not slide away"
shot(window, "4b-fullscreen-hidden")
window.poke()
pause(0.6)
assert window.panel_shown and window.panel.y() < window.screen.height(), "controls did not come back"
shot(window, "4c-fullscreen-controls")
window.toggle_fullscreen()
pause(1)
assert not window.isFullScreen() and window.panel.parent() is window and window.panel.isVisible()
assert not window.title.isVisible() and window.edit_bar.isVisible()
shot(window, "4d-windowed-again")


Video.blank = True
wait(lambda: window.screen.warning, 10)
shot(window, "5-no-face")
Video.blank = False
wait(lambda: not window.screen.warning, 10)
window.toggle()
assert window.camera is None and window.screen.image is None and window.start.text() == "Start camera"
assert window.title.isVisible()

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
print("app test passed")
