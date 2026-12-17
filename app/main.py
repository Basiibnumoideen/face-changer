"""Face Changer: click a face, press Start."""
import ctypes
import importlib
import shutil
import sys
import threading
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG = HERE.parent / "models/app.log"
TITLE = "Face Changer"


def fatal(error):
    """Startup failures must be visible: pythonw has no console."""
    LOG.parent.mkdir(exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as log:
        log.write("".join(traceback.format_exception(error)))
    ctypes.windll.user32.MessageBoxW(None, f"{TITLE} could not start:\n{error}\n\nDetails: {LOG}", TITLE, 0x10)
    sys.exit(1)


if sys.stdout is None:  # pythonw: libraries that print would crash without somewhere to write
    LOG.parent.mkdir(exist_ok=True)
    sys.stdout = sys.stderr = open(LOG, "w", encoding="utf-8", buffering=1)
try:
    import torch  # noqa: F401  before Qt, so their DLLs do not clash
    import cv2
    from PySide6.QtCore import QEvent, QFile, QLockFile, QPoint, QPropertyAnimation, QRect, QRectF, Qt, QThread, QTimer, Signal
    from PySide6.QtGui import QColor, QFont, QIcon, QImage, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, \
        QShortcut
    from PySide6.QtWidgets import (QApplication, QButtonGroup, QFileDialog, QHBoxLayout, QInputDialog, QLabel,
                                   QMenu, QMessageBox, QPushButton, QScrollArea, QSizePolicy, QToolButton,
                                   QVBoxLayout, QWidget)
except Exception as error:
    fatal(error)

PHOTO_FILTER = "Photos (*.jpg *.jpeg *.png *.webp *.bmp)"
BG, SURFACE, LINE, TEXT, MUTED = "#1c1e22", "#26292f", "#383c44", "#eceef1", "#9aa1ac"
ACCENT, STOP = "#f2b441", "#e0604c"
STYLE = f"""
QWidget {{ background: {BG}; color: {TEXT}; font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: 14px; }}
QLabel#title {{ font-family: 'Segoe UI Variable Display', 'Segoe UI'; font-size: 22px; font-weight: 600; }}
QLabel#status {{ background: {SURFACE}; color: {MUTED}; border-radius: 14px; padding: 5px 14px; }}
QPushButton {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 8px; padding: 7px 16px; }}
QPushButton:hover {{ border-color: {MUTED}; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton:disabled {{ color: #6b717c; border-color: {LINE}; }}
QPushButton#start {{ background: {ACCENT}; color: #1c1e22; border: 2px solid {ACCENT}; border-radius: 24px;
                     font-size: 16px; font-weight: 600; min-width: 220px; min-height: 44px; padding: 0 20px; }}
QPushButton#start:focus {{ border-color: {TEXT}; }}
QPushButton#start[live="true"] {{ background: {STOP}; border-color: {STOP}; color: white; }}
QPushButton#start:disabled {{ background: {SURFACE}; border-color: {LINE}; color: #6b717c; }}
QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 10px; padding: 8px 4px;
               color: {MUTED}; }}
QToolButton:hover {{ background: {SURFACE}; }}
QToolButton:focus {{ border-color: {ACCENT}; }}
QToolButton:checked {{ color: {TEXT}; font-weight: 600; }}
QScrollArea {{ border: none; }}
QWidget#panel[overlay="true"] {{ background: rgba(20, 21, 25, 228); border: 1px solid {LINE}; border-radius: 20px; }}
#panel[overlay="true"] QScrollArea, #panel[overlay="true"] QScrollArea > QWidget,
#panel[overlay="true"] QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:horizontal {{ height: 8px; background: transparent; }}
QScrollBar::handle:horizontal {{ background: {LINE}; border-radius: 4px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QMenu {{ background: {SURFACE}; border: 1px solid {LINE}; padding: 4px; }}
QMenu::item {{ padding: 6px 24px; }}
QMenu::item:selected {{ background: {LINE}; }}
"""


def qimage(bgr):
    height, width = bgr.shape[:2]
    return QImage(bgr.data, width, height, bgr.strides[0], QImage.Format.Format_BGR888).copy()


def round_face(image, box=None, selected=False, size=72):
    """A circular headshot, ringed when selected. image=None draws the 'add' tile."""
    full = size * 2  # drawn at double size so it stays sharp on scaled displays
    picture = QPixmap(full, full)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    inner = QRectF(10, 10, full - 20, full - 20)
    circle = QPainterPath()
    circle.addEllipse(inner)
    if image is None:
        painter.setPen(QPen(QColor(MUTED), 3, Qt.PenStyle.DashLine))
        painter.drawPath(circle)
        painter.setPen(QPen(QColor(TEXT), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        middle = full // 2
        painter.drawLine(middle - 22, middle, middle + 22, middle)
        painter.drawLine(middle, middle - 22, middle, middle + 22)
    else:
        left, top, right, bottom = box
        height, width = image.shape[:2]
        side = min(int(max(right - left, bottom - top) * 1.6), width, height)  # a tight photo has no margin
        x = max(0, min(int((left + right - side) / 2), width - side))
        y = max(0, min(int((top + bottom - side) / 2 - side * 0.04), height - side))
        painter.setClipPath(circle)
        painter.drawImage(inner, qimage(image), QRectF(x, y, side, side))
        painter.setClipping(False)
    if selected:
        painter.setPen(QPen(QColor(ACCENT), 8))
        painter.drawEllipse(QRectF(5, 5, full - 10, full - 10))
    painter.end()
    picture.setDevicePixelRatio(2)
    return picture


class Screen(QWidget):
    """The video, or a message saying what to do."""
    doubleClicked = Signal()

    def __init__(self):
        super().__init__()
        self.image, self.head, self.hint, self.warning = None, "", "", ""
        self.radius = 16
        self.setMinimumSize(480, 270)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def message(self, head, hint=""):
        self.image, self.head, self.hint, self.warning = None, head, hint, ""
        self.update()

    def show_frame(self, image, warning):
        self.image, self.warning = image, warning
        self.update()

    def mouseDoubleClickEvent(self, _):
        self.doubleClicked.emit()

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.radius == 0:  # full screen: black all round
            painter.fillRect(self.rect(), QColor("#000000"))
        area = QRectF(self.rect())
        if self.image is not None:  # keep the camera's shape, centred
            scale = min(area.width() / self.image.width(), area.height() / self.image.height())
            width, height = self.image.width() * scale, self.image.height() * scale
            area = QRectF((area.width() - width) / 2, (area.height() - height) / 2, width, height)
        clip = QPainterPath()
        clip.addRoundedRect(area, self.radius, self.radius)
        painter.fillPath(clip, QColor("#121316"))
        painter.setClipPath(clip)
        if self.image is not None:
            painter.drawImage(area, self.image)
            if self.warning:
                band = QRectF(area.left(), area.bottom() - 52, area.width(), 52)
                painter.fillRect(band, QColor(0, 0, 0, 190))
                painter.setPen(QColor(ACCENT))
                painter.drawText(band, Qt.AlignmentFlag.AlignCenter, self.warning)
            return
        painter.setPen(QColor(TEXT))
        painter.setFont(QFont("Segoe UI Variable Display", 16, QFont.Weight.DemiBold))
        painter.drawText(area.adjusted(30, 0, -30, -36), Qt.AlignmentFlag.AlignCenter, self.head)
        painter.setPen(QColor(MUTED))
        painter.setFont(QFont("Segoe UI Variable Text", 11))
        painter.drawText(area.adjusted(30, 40, -30, 0),
                         Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.hint)


class Loader(QThread):
    """Loads the models and every character's face, so switching is instant."""
    ready = Signal(object)
    failed = Signal(object)

    def run(self):
        try:
            engine = importlib.import_module("swap")
            analyser, swapper = engine.load()
            cards = {name: make_card(engine, analyser, photos) for name, photos in engine.characters().items()}
            self.ready.emit((engine, analyser, swapper, cards))
        except Exception as error:
            self.failed.emit(error)


def make_card(engine, analyser, photos):
    """(face to swap in, thumbnail image, thumbnail box) or None if no photo shows a face."""
    try:
        source = engine.character(analyser, photos)
        for path in photos:
            face = engine.face_in(analyser, path)
            if face is not None:
                return source, engine.read(path), tuple(face.bbox)
    except (ValueError, OSError):
        traceback.print_exc()
    return None


class Camera(QThread):
    """Reads the camera and swaps, away from the buttons so they never stutter."""
    frame = Signal(object, bool, float)
    failed = Signal(str)

    def __init__(self, app):
        super().__init__(app)
        self.app, self.running, self.shown = app, True, True

    def run(self):
        camera = None
        try:
            engine = self.app.engine
            camera = engine.open_camera()
            last, rate = time.perf_counter(), 0.0
            while self.running:
                ok, image = camera.read()
                if not ok:
                    raise RuntimeError("The camera stopped sending video.")
                with self.app.models:
                    result = engine.swap(self.app.analyser, self.app.swapper, image, self.app.source)
                now = time.perf_counter()
                rate, last = 0.9 * rate + 0.1 / max(now - last, 1e-3), now
                if self.shown:  # skip rather than queue up if the window is busy
                    self.shown = False
                    # mirrored like a selfie; swap returns the input itself when it finds no face
                    self.frame.emit(qimage(cv2.flip(result, 1)), result is not image, rate)
        except Exception as error:
            traceback.print_exc()
            self.failed.emit(str(error))
        finally:
            if camera is not None:
                camera.release()


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.engine = self.analyser = self.swapper = self.source = self.camera = None
        self.cards, self.selected, self.missed = {}, None, 0
        self.models = threading.Lock()
        self.setWindowTitle(TITLE)
        self.setAcceptDrops(True)
        self.resize(1040, 820)

        self.fullscreen = self.panel_shown = False
        self.last_mouse = None
        self.page = layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 14)
        layout.setSpacing(12)
        self.header = QWidget()
        top = QHBoxLayout(self.header)
        top.setContentsMargins(0, 0, 0, 0)
        self.title = QLabel(TITLE, objectName="title")
        self.status = QLabel("Loading", objectName="status")
        top.addWidget(self.title)
        top.addStretch()
        top.addWidget(self.status)
        layout.addWidget(self.header)

        self.screen = Screen()
        self.screen.doubleClicked.connect(self.toggle_fullscreen)
        layout.addWidget(self.screen, 1)

        # everything under the video. In full screen it floats over the video and slides away
        self.panel = QWidget(objectName="panel")
        self.panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        below = QVBoxLayout(self.panel)
        below.setContentsMargins(0, 0, 0, 0)
        below.setSpacing(12)

        self.start = QPushButton("Start camera", objectName="start")
        self.start.clicked.connect(self.toggle)
        self.start.setEnabled(False)
        self.start.setCursor(Qt.CursorShape.PointingHandCursor)
        self.full = QPushButton("Full screen")
        self.full.setToolTip("F11")
        self.full.setFixedWidth(150)
        self.full.setCursor(Qt.CursorShape.PointingHandCursor)
        self.full.clicked.connect(self.toggle_fullscreen)
        row = QHBoxLayout()
        row.addSpacing(150)  # as wide as the full screen button, so Start stays in the middle
        row.addStretch()
        row.addWidget(self.start)
        row.addStretch()
        row.addWidget(self.full)
        below.addLayout(row)

        strip = QWidget()
        self.tiles = QHBoxLayout(strip)
        self.tiles.setContentsMargins(0, 0, 0, 0)
        self.tiles.setSpacing(6)
        scroll = QScrollArea()
        scroll.setWidget(strip)
        scroll.setWidgetResizable(True)
        scroll.setFixedHeight(128)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        below.addWidget(scroll)

        self.edit_bar = QWidget()
        actions = QHBoxLayout(self.edit_bar)
        actions.setContentsMargins(0, 0, 0, 0)
        self.actions = []
        actions.addStretch()
        for text, action in (("Add photos", self.add_photos), ("Rename", self.rename), ("Remove", self.remove)):
            button = QPushButton(text)
            button.clicked.connect(lambda _, run=action: run())
            self.actions.append(button)
            actions.addWidget(button)
        actions.addStretch()
        below.addWidget(self.edit_bar)
        layout.addWidget(self.panel)

        self.slide = QPropertyAnimation(self.panel, b"pos", self)
        self.slide.setDuration(220)
        self.hide_timer = QTimer(self, singleShot=True)
        self.hide_timer.timeout.connect(self.autohide)
        QApplication.instance().installEventFilter(self)
        QShortcut(QKeySequence(Qt.Key.Key_F11), self, activated=self.toggle_fullscreen)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=lambda: self.set_fullscreen(False))
        QShortcut(QKeySequence(Qt.Key.Key_Space), self, activated=self.start.click)
        self.screen.message("Getting ready", "Loading the face models. This takes about 20 seconds.")
        self.draw_tiles()
        self.loader = Loader(self)
        self.loader.ready.connect(self.loaded)
        self.loader.failed.connect(self.load_failed)

    # ---- loading and the character strip

    def loaded(self, parts):
        self.engine, self.analyser, self.swapper, self.cards = parts
        self.start.setEnabled(True)
        self.status.setText("Ready")
        self.select(next((name for name, card in self.cards.items() if card), None))

    def load_failed(self, error):
        fatal(error)

    def draw_tiles(self):
        while self.tiles.count():
            widget = self.tiles.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()
        self.group = QButtonGroup(self)
        self.tiles.addStretch()
        for name, card in self.cards.items():
            tile = self.tile(name)
            icon = QIcon()
            image, box = (card[1], card[2]) if card else (None, None)
            icon.addPixmap(round_face(image, box), QIcon.Mode.Normal, QIcon.State.Off)
            icon.addPixmap(round_face(image, box, True), QIcon.Mode.Normal, QIcon.State.On)
            tile.setIcon(icon)
            tile.setCheckable(True)
            tile.setChecked(name == self.selected)
            tile.setToolTip(name if card else f"{name}: no face found in its photos")
            tile.clicked.connect(lambda _, chosen=name: self.select(chosen))
            tile.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            tile.customContextMenuRequested.connect(lambda point, chosen=name, on=tile: self.menu(chosen, on, point))
            self.group.addButton(tile)
            self.tiles.addWidget(tile)
        add = self.tile("Add character")
        add.setIcon(QIcon(round_face(None)))
        add.setEnabled(self.engine is not None)
        add.clicked.connect(lambda: self.add())
        self.tiles.addWidget(add)
        self.tiles.addStretch()
        for button in self.actions:
            button.setEnabled(self.selected is not None)

    def tile(self, text):
        tile = QToolButton()
        shown = tile.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, 98)
        tile.setText(shown.replace("&", "&&"))
        tile.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        tile.setIconSize(round_face(None).deviceIndependentSize().toSize())
        tile.setFixedSize(112, 116)
        tile.setCursor(Qt.CursorShape.PointingHandCursor)
        return tile

    def menu(self, name, tile, point):
        menu = QMenu(self)
        menu.addAction("Add photos", lambda: self.add_photos(name))
        menu.addAction("Rename", lambda: self.rename(name))
        menu.addAction("Remove", lambda: self.remove(name))
        menu.exec(tile.mapToGlobal(point))

    def select(self, name):
        card = self.cards.get(name)
        if name is not None and card is None:  # broken character: allow fixing it, never swap with it
            self.stop()
        self.selected = name
        self.source = card[0] if card else None
        self.draw_tiles()
        if not self.camera:
            self.idle()

    def idle(self):
        if self.source is not None:
            self.screen.message(f"{self.selected} is ready", "Press Start camera, or the Space bar.")
        elif self.selected:
            self.screen.message("No face found", "Add a clear photo of this person's face, then try again.")
        else:
            self.screen.message("Add your first character",
                                "Click Add character, or drop a photo of one person's face onto this window.")

    # ---- camera

    def toggle(self):
        if self.camera:
            self.stop()
            self.idle()
            return
        if self.source is None:
            self.idle()
            return
        self.screen.message("Starting the camera")
        self.missed = 0
        self.camera = Camera(self)
        self.camera.frame.connect(self.show_frame)
        self.camera.failed.connect(self.camera_failed)
        self.set_live(True)
        self.camera.start()

    def set_live(self, live):
        self.start.setText("Stop" if live else "Start camera")
        self.start.setProperty("live", live)
        self.start.style().polish(self.start)
        self.status.setText("Starting" if live else "Ready")
        self.refresh_header()
        if self.fullscreen:  # controls float away while the camera runs, and stay when it does not
            self.poke() if live else self.move_panel(True)

    def show_frame(self, image, found, rate):
        camera = self.sender()
        if camera is not self.camera:  # a late frame from a camera already stopped
            return
        camera.shown = True
        self.missed = 0 if found else self.missed + 1
        warning = "Can't see your face. Look at the camera, or move into the light." if self.missed > 8 else ""
        self.screen.show_frame(image, warning)
        self.status.setText(f"Live, {rate:.0f} frames a second")

    def camera_failed(self, text):
        if self.sender() is not self.camera:
            return
        self.stop()
        self.screen.message("The camera isn't working", f"{text} Then press Start camera again.")

    def stop(self):
        if self.camera:
            camera, self.camera = self.camera, None
            camera.running = False
            camera.wait()
            camera.deleteLater()
            self.set_live(False)

    # ---- characters

    def ask_photos(self):
        return QFileDialog.getOpenFileNames(self, "Choose photos of one person", "", PHOTO_FILTER)[0]

    def add(self, files=None):
        if self.engine is None:
            return
        files = files or self.ask_photos()
        if not files:
            return
        name, ok = QInputDialog.getItem(self, "Add character", "Name (pick an existing one to add photos to it):",
                                        ["", *self.cards], 0, True)
        if ok:
            self.save(name, files)

    def add_photos(self, name=None):
        name = name or self.selected
        files = self.ask_photos() if name else []
        if files:
            self.save(name, files)

    def save(self, name, files):
        try:
            with self.models:
                notes = self.photo_notes(files)
                name = self.engine.add_character(self.analyser, name, files)
                self.cards[name] = make_card(self.engine, self.analyser, self.engine.characters()[name])
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, TITLE, str(error))
            return
        self.cards = dict(sorted(self.cards.items()))
        self.select(name)
        if notes:
            QMessageBox.information(self, TITLE, "\n".join(notes))

    def photo_notes(self, files):
        """What would make the likeness worse, in words the user can act on."""
        notes = []
        for file in files:
            image = self.engine.read(file)
            faces = [] if image is None else self.engine.faces(self.analyser, image)
            label = Path(file).name
            if not faces:
                notes.append(f"{label}: no face found, so it was skipped.")
                continue
            if len(faces) > 1:
                notes.append(f"{label}: several faces. Only the largest one is used.")
            if max(f.bbox[2] - f.bbox[0] for f in faces) < 120:
                notes.append(f"{label}: the face is small. A closer photo gives a better likeness.")
        return notes

    def rename(self, name=None):
        name = name or self.selected
        if not name:
            return
        new, ok = QInputDialog.getText(self, "Rename", "New name:", text=name)
        if not ok:
            return
        try:
            new = self.engine.rename_character(name, new)
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, TITLE, str(error))
            return
        self.cards[new] = self.cards.pop(name)
        self.cards = dict(sorted(self.cards.items()))
        self.select(new if self.selected == name else self.selected)

    def confirm(self, question):
        return QMessageBox.question(self, TITLE, question) == QMessageBox.StandardButton.Yes

    def remove(self, name=None):
        name = name or self.selected
        if not name or not self.confirm(f"Move {name} and its photos to the Recycle Bin?"):
            return
        folder = self.engine.CHARACTERS / name
        result = QFile.moveToTrash(str(folder))
        if not (result[0] if isinstance(result, tuple) else result):
            QMessageBox.warning(self, TITLE, f"Could not remove it. Close anything using\n{folder}")
            return
        del self.cards[name]
        if self.selected == name:
            self.stop()
            self.select(next((n for n, card in self.cards.items() if card), None))
        else:
            self.draw_tiles()

    # ---- full screen

    def refresh_header(self):
        """No title while the camera runs or in full screen: only the video."""
        self.title.setVisible(self.camera is None and not self.fullscreen)
        self.header.setVisible(not self.fullscreen)

    def toggle_fullscreen(self):
        self.set_fullscreen(not self.fullscreen)

    def set_fullscreen(self, on):
        if on == self.fullscreen:
            return
        self.fullscreen = on
        self.hide_timer.stop()
        self.slide.stop()
        self.panel.setProperty("overlay", on)
        if on:
            self.was_maximized = self.isMaximized()
            self.page.removeWidget(self.panel)
            self.panel.setParent(self.screen)
            self.page.setContentsMargins(0, 0, 0, 0)
            self.page.setSpacing(0)
            self.panel.layout().setContentsMargins(18, 14, 18, 14)
        else:
            self.page.setContentsMargins(20, 16, 20, 14)
            self.page.setSpacing(12)
            self.panel.layout().setContentsMargins(0, 0, 0, 0)
            self.page.addWidget(self.panel)
            self.screen.unsetCursor()
        self.panel.style().unpolish(self.panel)
        self.panel.style().polish(self.panel)
        self.panel.show()
        self.edit_bar.setVisible(not on)
        self.full.setText("Exit full screen" if on else "Full screen")
        self.screen.radius = 0 if on else 16
        self.screen.update()
        self.refresh_header()
        if on:
            self.showFullScreen()
            self.move_panel(True, animate=False)
            if self.camera:
                self.hide_timer.start(2500)
        else:
            self.showMaximized() if self.was_maximized else self.showNormal()

    def panel_spot(self, shown):
        width = min(self.screen.width() - 40, 1100)
        height = self.panel.sizeHint().height()
        y = self.screen.height() - height - 24 if shown else self.screen.height() + 12
        return QRect((self.screen.width() - width) // 2, y, width, height)

    def move_panel(self, shown, animate=True):
        spot = self.panel_spot(shown)
        self.slide.stop()
        self.panel.resize(spot.size())
        self.panel_shown = shown
        self.screen.setCursor(Qt.CursorShape.ArrowCursor if shown else Qt.CursorShape.BlankCursor)
        if animate:
            self.slide.setStartValue(self.panel.pos())
            self.slide.setEndValue(spot.topLeft())
            self.slide.start()
        else:
            self.panel.move(spot.topLeft())
        self.panel.raise_()

    def poke(self):
        """The mouse moved or a key was pressed in full screen: show the controls for a while."""
        if not self.panel_shown:
            self.move_panel(True)
        if self.camera:
            self.hide_timer.start(2500)

    def autohide(self):
        if self.fullscreen and self.camera:
            if self.panel.underMouse():
                self.hide_timer.start(2500)
            else:
                self.move_panel(False)

    def eventFilter(self, _, event):
        kind = event.type()
        if self.fullscreen and kind in (QEvent.Type.MouseMove, QEvent.Type.KeyPress):
            # Qt repeats a move when widgets slide under a still mouse: only real moves count
            spot = event.globalPosition().toPoint() if kind == QEvent.Type.MouseMove else None
            if spot is None or spot != self.last_mouse:
                self.last_mouse = spot or self.last_mouse
                self.poke()
        return False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.fullscreen:
            self.move_panel(self.panel_shown, animate=False)

    # ---- window

    def dragEnterEvent(self, event):
        if self.engine is not None and event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        allowed = self.engine.PHOTOS
        files = [url.toLocalFile() for url in event.mimeData().urls()
                 if Path(url.toLocalFile()).suffix.lower() in allowed]
        if files:
            self.add(files)
        else:
            QMessageBox.warning(self, TITLE, "Drop photo files (jpg, png, webp or bmp).")

    def closeEvent(self, event):
        self.stop()
        self.loader.wait()
        event.accept()


def main():
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FaceChanger.App")  # own taskbar icon
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setWindowIcon(QIcon(str(HERE / "icon.ico")))
    lock = QLockFile(str(HERE.parent / "models/app.lock"))
    if not lock.tryLock(100):
        QMessageBox.information(None, TITLE, "Face Changer is already open.")
        return 0
    sys.path.insert(0, str(HERE))
    window = Window()
    window.show()
    window.loader.start()
    return app.exec()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        fatal(error)
