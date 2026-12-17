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
    from PySide6.QtCore import QEvent, QFile, QLockFile, QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt, QThread, \
        QTimer, Signal
    from PySide6.QtGui import QColor, QFont, QIcon, QImage, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, \
        QPolygonF, QShortcut
    from PySide6.QtWidgets import (QApplication, QButtonGroup, QDialog, QFileDialog, QHBoxLayout,
                                   QInputDialog, QLabel, QMenu, QMessageBox, QPushButton, QScrollArea,
                                   QSizePolicy, QToolButton, QVBoxLayout, QWidget)
except Exception as error:
    fatal(error)

PHOTO_FILTER = "Photos (*.jpg *.jpeg *.png *.webp *.bmp)"
MARGINS = (14, 10, 14, 12)
SEEN = HERE.parent / "models/help_seen"  # exists once the how-to-add guide has been shown
BG, SURFACE, LINE, TEXT, MUTED = "#1c1e22", "#26292f", "#383c44", "#eceef1", "#9aa1ac"
ACCENT, STOP = "#f2b441", "#e0604c"
ROUND, TILE = 48, 64  # button and face sizes
STYLE = f"""
QWidget {{ background: {BG}; color: {TEXT}; font-family: 'Segoe UI Variable Text', 'Segoe UI'; font-size: 14px; }}
QDialog QLabel {{ background: transparent; }}
QPushButton {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 8px; padding: 7px 16px; }}
QPushButton:hover {{ border-color: {MUTED}; }}
QPushButton:focus {{ border-color: {ACCENT}; }}
QPushButton#round {{ background: #2c2f37; border: 2px solid transparent; border-radius: {ROUND // 2}px; padding: 0;
                     min-width: {ROUND}px; max-width: {ROUND}px; min-height: {ROUND}px; max-height: {ROUND}px; }}
QPushButton#round:hover {{ background: #3a3e48; }}
QPushButton#round:focus {{ border-color: {TEXT}; }}
QPushButton#round:disabled {{ background: #23252b; }}
QPushButton#round[role="go"] {{ background: {ACCENT}; }}
QPushButton#round[role="go"]:hover {{ background: #f6c668; }}
QPushButton#round[role="go"]:disabled {{ background: #3b3a34; }}
QPushButton#round[role="stop"] {{ background: {STOP}; }}
QPushButton#round[role="stop"]:hover {{ background: #e97562; }}
QPushButton#flat {{ background: transparent; border: 2px solid transparent; border-radius: 22px; padding: 0;
                    min-width: 44px; max-width: 44px; min-height: 44px; max-height: 44px; }}
QPushButton#flat:hover {{ background: #2c2f37; }}
QPushButton#flat:focus {{ border-color: {TEXT}; }}
QWidget#bar {{ background: #23252b; border-radius: 32px; }}
QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 10px; padding: 6px 2px;
               color: {MUTED}; font-size: 12px; }}
QToolButton:hover {{ background: {SURFACE}; }}
QToolButton:focus {{ border-color: {ACCENT}; }}
QToolButton:checked {{ color: {TEXT}; font-weight: 600; }}
QToolButton#pill {{ background: #2c2f37; border: 2px solid transparent; border-radius: 16px; padding: 3px 14px; }}
QToolButton#pill:hover {{ background: #3a3e48; }}
QToolButton#pill:focus {{ border-color: {TEXT}; }}
QScrollArea {{ border: none; }}
QWidget#panel[overlay="true"] {{ background: rgba(20, 21, 25, 228); border: 1px solid {LINE}; border-radius: 24px; }}
#panel[overlay="true"] QScrollArea, #panel[overlay="true"] QScrollArea > QWidget,
#panel[overlay="true"] QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:horizontal {{ height: 8px; background: transparent; }}
QScrollBar::handle:horizontal {{ background: {LINE}; border-radius: 4px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QMenu {{ background: {SURFACE}; border: 1px solid {LINE}; padding: 4px; }}
QMenu::item {{ padding: 6px 24px; }}
QMenu::item:selected {{ background: {LINE}; }}
"""


def draw_icon(p, kind):
    """One simple line icon on a 24 x 24 grid, the pen already set."""
    def lines(*points):
        p.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))
    if kind == "camera":
        p.drawRoundedRect(QRectF(3, 7, 13, 10), 2.5, 2.5)
        lines((16, 11), (21, 7.5), (21, 16.5), (16, 13))
    elif kind == "stop":
        p.setBrush(p.pen().color())
        p.drawRoundedRect(QRectF(6.5, 6.5, 11, 11), 2.5, 2.5)
    elif kind == "add":
        p.drawEllipse(QPointF(9, 8), 3.6, 3.6)
        path = QPainterPath(QPointF(2.5, 20))
        path.cubicTo(2.5, 12, 15.5, 12, 15.5, 20)
        p.drawPath(path)
        p.drawLine(QPointF(19, 11), QPointF(19, 19))
        p.drawLine(QPointF(15, 15), QPointF(23, 15))
    elif kind == "help":
        p.drawEllipse(QPointF(12, 12), 9.5, 9.5)
        path = QPainterPath(QPointF(9.3, 9.6))
        path.cubicTo(9.5, 5.6, 14.9, 5.6, 14.8, 9.4)
        path.cubicTo(14.8, 11.6, 12, 11.6, 12, 14)
        p.drawPath(path)
        p.drawPoint(QPointF(12, 17.4))
    elif kind == "full":  # corners point outwards
        lines((4, 9), (4, 4), (9, 4)), lines((15, 4), (20, 4), (20, 9))
        lines((20, 15), (20, 20), (15, 20)), lines((9, 20), (4, 20), (4, 15))
    elif kind == "exit_full":  # corners point inwards
        lines((9, 4), (9, 9), (4, 9)), lines((20, 9), (15, 9), (15, 4))
        lines((15, 20), (15, 15), (20, 15)), lines((4, 15), (9, 15), (9, 20))
    elif kind == "chevron_down":
        lines((6, 9), (12, 15), (18, 9))
    elif kind == "chevron_up":
        lines((6, 15), (12, 9), (18, 15))
    elif kind == "people":
        p.drawEllipse(QPointF(9, 8), 3.2, 3.2)
        path = QPainterPath(QPointF(2.5, 19.5))
        path.cubicTo(2.5, 12.5, 15.5, 12.5, 15.5, 19.5)
        p.drawPath(path)
        p.drawArc(QRectF(14.5, 5.2, 5.6, 5.6), 90 * 16, -250 * 16)
        path = QPainterPath(QPointF(17, 13.6))
        path.cubicTo(20.5, 13.8, 21.5, 16.5, 21.5, 19)
        p.drawPath(path)
    elif kind == "photo":
        p.drawRoundedRect(QRectF(3, 5, 18, 14), 2.5, 2.5)
        p.drawEllipse(QPointF(8.5, 10), 1.6, 1.6)
        lines((4.5, 17.5), (10, 12.5), (14, 16), (16.5, 13.5), (20, 17))


def icon(kinds, color=TEXT, size=24):
    """A QIcon of one or more line icons side by side."""
    kinds = (kinds,) if isinstance(kinds, str) else kinds
    scale = 2 * size / 24  # drawn at double size so it stays sharp on scaled displays
    picture = QPixmap(int(24 * scale * len(kinds)), int(24 * scale))
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(scale, scale)
    painter.setPen(QPen(QColor(color), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    for kind in kinds:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        draw_icon(painter, kind)
        painter.translate(24, 0)
    painter.end()
    picture.setDevicePixelRatio(2)
    return QIcon(picture)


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
        self.image, self.head, self.hint, self.warning, self.badge = None, "", "", "", ""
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
        else:
            painter.setPen(QColor(TEXT))
            painter.setFont(QFont("Segoe UI Variable Display", 16, QFont.Weight.DemiBold))
            painter.drawText(area.adjusted(30, 0, -30, -36), Qt.AlignmentFlag.AlignCenter, self.head)
            painter.setPen(QColor(MUTED))
            painter.setFont(QFont("Segoe UI Variable Text", 11))
            painter.drawText(area.adjusted(30, 40, -30, 0),
                             Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.hint)
        painter.setClipping(False)
        if self.badge:  # a small chip in the corner: the name, or how the video is doing
            painter.setFont(QFont("Segoe UI Variable Text", 10))
            chip = QRectF(area.left() + 12, area.top() + 12, 0, 26)
            chip.setWidth(painter.fontMetrics().horizontalAdvance(self.badge) + 24)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 150))
            painter.drawRoundedRect(chip, 13, 13)
            painter.setPen(QColor(TEXT))
            painter.drawText(chip, Qt.AlignmentFlag.AlignCenter, self.badge)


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


class HelpDialog(QDialog):
    """How to add a character, in three pictures."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("How to add a character")
        self.setModal(True)
        page = QVBoxLayout(self)
        page.setContentsMargins(28, 24, 28, 22)
        page.setSpacing(18)
        steps = QHBoxLayout()
        steps.setSpacing(14)
        for kind, head, text in (
                ("photo", "Pick clear photos", "Three to five photos of one person. The face looks at the camera, "
                                               "the light is good, and nothing covers it."),
                ("add", "Add them", "Press the + button, or drag the photos onto this window. "
                                    "Then type a name."),
                ("camera", "Use it", "Click the new face at the bottom, then press the camera button.")):
            card = QWidget()
            card.setFixedWidth(210)
            inside = QVBoxLayout(card)
            inside.setContentsMargins(0, 0, 0, 0)
            inside.setSpacing(8)
            picture = QLabel()
            picture.setPixmap(icon(kind, ACCENT, 44).pixmap(44, 44))
            heading = QLabel(head)
            heading.setStyleSheet("font-size: 16px; font-weight: 600;")
            words = QLabel(text)
            words.setWordWrap(True)
            words.setStyleSheet(f"color: {MUTED};")
            for widget in (picture, heading, words):
                inside.addWidget(widget)
            inside.addStretch()
            steps.addWidget(card)
        page.addLayout(steps)
        tip = QLabel("Right-click a face to add photos, rename it or remove it. "
                     "The arrow above the faces hides or shows them. F11 is full screen.")
        tip.setWordWrap(True)
        tip.setStyleSheet(f"color: {MUTED};")
        page.addWidget(tip)
        done = QPushButton("Got it")
        done.setDefault(True)
        done.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(done)
        page.addLayout(row)


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.engine = self.analyser = self.swapper = self.source = self.camera = self.guide = None
        self.cards, self.selected, self.missed, self.card_name = {}, None, 0, ""
        self.models = threading.Lock()
        self.setWindowTitle(TITLE)
        self.setAcceptDrops(True)
        self.resize(1040, 820)

        self.fullscreen = self.panel_shown = False
        self.models_shown = True
        self.last_mouse = None
        self.page = layout = QVBoxLayout(self)
        layout.setContentsMargins(*MARGINS)
        layout.setSpacing(10)

        self.screen = Screen()
        self.screen.doubleClicked.connect(self.toggle_fullscreen)
        layout.addWidget(self.screen, 1)

        # everything under the video. In full screen it floats over the video and slides away
        self.panel = QWidget(objectName="panel")
        self.panel.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        below = QVBoxLayout(self.panel)
        below.setContentsMargins(0, 0, 0, 0)
        below.setSpacing(8)

        self.pill = QToolButton(objectName="pill")
        self.pill.setIconSize(QSize(48, 24))
        self.pill.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pill.clicked.connect(lambda: self.set_models(not self.models_shown))
        below.addWidget(self.pill, 0, Qt.AlignmentFlag.AlignHCenter)

        strip = QWidget()
        self.tiles = QHBoxLayout(strip)
        self.tiles.setContentsMargins(0, 0, 0, 0)
        self.tiles.setSpacing(4)
        self.strip = QScrollArea()
        self.strip.setWidget(strip)
        self.strip.setWidgetResizable(True)
        self.strip.setFixedHeight(TILE + 50)
        self.strip.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        below.addWidget(self.strip)

        self.start = self.round_button("camera", "Start camera (Space)", self.toggle)
        self.start.setEnabled(False)
        self.add_button = self.round_button("add", "Add a character", lambda: self.add())
        self.add_button.setEnabled(False)
        self.help_button = self.round_button("help", "How to add a character", self.show_help)
        self.full = QPushButton(objectName="flat")
        self.full.setIconSize(QSize(24, 24))
        self.full.setCursor(Qt.CursorShape.PointingHandCursor)
        self.full.clicked.connect(self.toggle_fullscreen)
        bar = QWidget(objectName="bar")
        bar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        buttons = QHBoxLayout(bar)
        buttons.setContentsMargins(8, 8, 8, 8)
        buttons.setSpacing(10)
        for button in (self.add_button, self.help_button, self.start):
            buttons.addWidget(button)
        row = QHBoxLayout()
        row.addSpacing(44)  # as wide as the full screen button, so the bar stays in the middle
        row.addStretch()
        row.addWidget(bar)
        row.addStretch()
        row.addWidget(self.full, 0, Qt.AlignmentFlag.AlignBottom)
        below.addLayout(row)
        layout.addWidget(self.panel)
        self.set_models(True)
        self.show_fullscreen_icon()

        self.slide = QPropertyAnimation(self.panel, b"pos", self)
        self.slide.setDuration(220)
        self.hide_timer = QTimer(self, singleShot=True)
        self.hide_timer.timeout.connect(self.autohide)
        QApplication.instance().installEventFilter(self)
        QShortcut(QKeySequence(Qt.Key.Key_F11), self, activated=self.toggle_fullscreen)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, activated=lambda: self.set_fullscreen(False))
        QShortcut(QKeySequence(Qt.Key.Key_Space), self, activated=self.start.click)
        self.screen.message("Getting ready", "Loading the face models. This takes about 20 seconds.")
        self.screen.badge = TITLE
        self.draw_tiles()
        self.loader = Loader(self)
        self.loader.ready.connect(self.loaded)
        self.loader.failed.connect(self.load_failed)

    def round_button(self, kind, tip, action):
        button = QPushButton(objectName="round")
        button.setIcon(icon(kind, "#1c1e22" if kind == "camera" else TEXT))
        button.setIconSize(QSize(24, 24))
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda: action())
        if kind == "camera":
            button.setProperty("role", "go")
        return button

    # ---- loading and the character strip

    def loaded(self, parts):
        self.engine, self.analyser, self.swapper, self.cards = parts
        self.start.setEnabled(True)
        self.add_button.setEnabled(True)
        self.card_name = self.engine.GPU_NAME
        self.screen.badge = f"{TITLE}  ·  {self.card_name}"
        self.select(next((name for name, card in self.cards.items() if card), None))
        if not SEEN.exists():  # the first time: show how to add a character
            SEEN.parent.mkdir(exist_ok=True)
            SEEN.write_text("shown", encoding="utf-8")
            QTimer.singleShot(500, self.show_help)

    def load_failed(self, error):
        fatal(error)

    def show_help(self):
        self.guide = HelpDialog(self)
        self.guide.open()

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
            picture = QIcon()
            image, box = (card[1], card[2]) if card else (None, None)
            picture.addPixmap(round_face(image, box, False, TILE), QIcon.Mode.Normal, QIcon.State.Off)
            picture.addPixmap(round_face(image, box, True, TILE), QIcon.Mode.Normal, QIcon.State.On)
            tile.setIcon(picture)
            tile.setCheckable(True)
            tile.setChecked(name == self.selected)
            tile.setToolTip(f"{name}\nRight-click to add photos, rename or remove" if card
                            else f"{name}: no face found in its photos")
            tile.clicked.connect(lambda _, chosen=name: self.select(chosen))
            tile.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            tile.customContextMenuRequested.connect(lambda point, chosen=name, on=tile: self.menu(chosen, on, point))
            self.group.addButton(tile)
            self.tiles.addWidget(tile)
        self.tiles.addStretch()

    def tile(self, text):
        tile = QToolButton()
        shown = tile.fontMetrics().elidedText(text, Qt.TextElideMode.ElideRight, 86)
        tile.setText(shown.replace("&", "&&"))
        tile.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        tile.setIconSize(QSize(TILE, TILE))
        tile.setFixedSize(94, TILE + 38)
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
            self.screen.message(f"{self.selected} is ready", "Press the camera button, or the Space bar.")
        elif self.selected:
            self.screen.message("No face found", "Right-click it and add a clear photo of this person's face.")
        else:
            self.screen.message("Add your first character",
                                "Press the + button, or drop a photo of one person's face onto this window. "
                                "The ? button shows how.")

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
        self.start.setIcon(icon("stop" if live else "camera", "white" if live else "#1c1e22"))
        self.start.setToolTip("Stop camera (Space)" if live else "Start camera (Space)")
        self.start.setProperty("role", "stop" if live else "go")
        self.start.style().polish(self.start)
        # the name is only shown while the camera is off: the video is all there is to see
        self.screen.badge = "Starting" if live else f"{TITLE}  ·  {self.card_name}"
        self.screen.update()
        if self.fullscreen:  # controls float away while the camera runs, and stay when it does not
            self.poke() if live else self.move_panel(True)

    def show_frame(self, image, found, rate):
        camera = self.sender()
        if camera is not self.camera:  # a late frame from a camera already stopped
            return
        camera.shown = True
        self.missed = 0 if found else self.missed + 1
        warning = "Can't see your face. Look at the camera, or move into the light." if self.missed > 8 else ""
        self.screen.badge = f"Live  ·  {rate:.0f} fps"
        self.screen.show_frame(image, warning)

    def camera_failed(self, text):
        if self.sender() is not self.camera:
            return
        self.stop()
        self.screen.message("The camera isn't working", f"{text} Then press the camera button again.")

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

    # ---- full screen and the row of faces

    def show_fullscreen_icon(self):
        self.full.setIcon(icon("exit_full" if self.fullscreen else "full"))
        self.full.setToolTip("Exit full screen (Esc)" if self.fullscreen else "Full screen (F11)")
        self.full.setAccessibleName(self.full.toolTip())

    def set_models(self, on):
        """Show or hide the row of faces."""
        self.models_shown = on
        self.strip.setVisible(on)
        self.pill.setIcon(icon(("chevron_down" if on else "chevron_up", "people")))
        self.pill.setToolTip("Hide characters" if on else "Show characters")
        self.pill.setAccessibleName(self.pill.toolTip())
        if self.fullscreen:
            self.move_panel(True, animate=False)
            self.poke()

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
            self.was_maximized, self.models_before = self.isMaximized(), self.models_shown
            self.page.removeWidget(self.panel)
            self.panel.setParent(self.screen)
            self.page.setContentsMargins(0, 0, 0, 0)
            self.page.setSpacing(0)
            self.panel.layout().setContentsMargins(18, 12, 18, 12)
        else:
            self.page.setContentsMargins(*MARGINS)
            self.page.setSpacing(10)
            self.panel.layout().setContentsMargins(0, 0, 0, 0)
            self.page.addWidget(self.panel)
            self.screen.unsetCursor()
        self.panel.style().unpolish(self.panel)
        self.panel.style().polish(self.panel)
        self.panel.show()
        self.show_fullscreen_icon()
        self.screen.radius = 0 if on else 16
        self.screen.update()
        if on:
            self.set_models(False)  # full screen is for watching: the faces come back with the arrow
            self.showFullScreen()
            self.move_panel(True, animate=False)
            if self.camera:
                self.hide_timer.start(2500)
        else:
            self.set_models(self.models_before)
            self.showMaximized() if self.was_maximized else self.showNormal()

    def panel_spot(self, shown):
        width = min(self.screen.width() - 40, 1100)
        height = self.panel.sizeHint().height()
        y = self.screen.height() - height - 24 if shown else self.screen.height() + 12
        return QRect((self.screen.width() - width) // 2, y, width, height)

    def move_panel(self, shown, animate=True):
        self.panel.layout().activate()  # the size depends on whether the faces are shown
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
