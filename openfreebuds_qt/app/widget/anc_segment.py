"""Sliding segmented control for ANC mode selection.

Replaces the three independent QToolButtons of the stock UI with a single
pill-shaped track and an animated thumb, so switching noise modes reads as
one control rather than three toggles.

Width is intentionally *not* fixed: the widget expands to whatever the
surrounding layout gives it, so the track lines up with the battery row
directly above. Only the height is pinned.
"""
from __future__ import annotations

from PyQt6.QtCore import (QEasingCurve, QPropertyAnimation, QRectF, Qt,
                          pyqtProperty, pyqtSignal)
from PyQt6.QtGui import QColor, QPainter, QPainterPath
from PyQt6.QtWidgets import QSizePolicy, QWidget

from openfreebuds_qt.constants import ASSETS_PATH
from openfreebuds_qt.utils.svg_icon import render_svg

# (protocol value, asset basename) — order is the visual order left to right.
SEGMENTS = (
    ("cancellation", "anc_on"),
    ("normal", "anc_off"),
    ("awareness", "anc_awr"),
)
INDEX_BY_MODE = {mode: i for i, (mode, _) in enumerate(SEGMENTS)}

TRACK_BG = "#f2f4f7"
THUMB_BG = "#ffffff"
THUMB_BORDER = "#e4e8ee"
HOVER_BG = "#ebeff5"

# The active glyph takes the accent colour so the eye lands on the current
# mode; the other two stay muted.
ICON_ACTIVE = "#1677ff"
ICON_IDLE = "#bfc6d1"

THUMB_PAD = 2.5
THUMB_HEIGHT = 38.0

# The ANC artwork leaves empty space at the bottom of its viewBox, which makes
# the visible glyph sit high inside the pill.
ICON_Y_OFFSET = 2


class OfbAncSegment(QWidget):
    """Pill-shaped 3-way selector animated between the mode glyphs."""

    modeChanged = pyqtSignal(str)

    def __init__(self, parent=None, icon_size: int = 30):
        super().__init__(parent)

        self._mode = "normal"
        self._index = float(INDEX_BY_MODE[self._mode])
        self._hover = -1
        self._icon_size = icon_size

        icon_root = ASSETS_PATH / "icon" / "main_window"
        self._icons_active = [
            render_svg(icon_root / f"{name}.svg", icon_size, ICON_ACTIVE)
            for _, name in SEGMENTS
        ]
        self._icons_idle = [
            render_svg(icon_root / f"{name}.svg", icon_size, ICON_IDLE)
            for _, name in SEGMENTS
        ]

        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(int(THUMB_HEIGHT + THUMB_PAD * 2))
        self.setMinimumWidth(120)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self._anim = QPropertyAnimation(self, b"thumbIndex", self)
        self._anim.setDuration(190)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    # -- animated thumb position ----------------------------------------
    def _get_thumb_index(self) -> float:
        return self._index

    def _set_thumb_index(self, value: float) -> None:
        self._index = float(value)
        self.update()

    thumbIndex = pyqtProperty(float, fget=_get_thumb_index, fset=_set_thumb_index)

    # -- geometry --------------------------------------------------------
    def _seg_width(self) -> float:
        return max(1.0, self.width() / len(SEGMENTS))

    # -- public API ------------------------------------------------------
    def mode(self) -> str:
        return self._mode

    def set_mode(self, mode: str, animate: bool = True) -> None:
        if mode not in INDEX_BY_MODE:
            return
        self._mode = mode
        target = float(INDEX_BY_MODE[mode])
        if animate and abs(target - self._index) > 0.01:
            self._anim.stop()
            self._anim.setStartValue(self._index)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._set_thumb_index(target)

    # -- painting --------------------------------------------------------
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        rect = QRectF(self.rect())
        radius = rect.height() / 2.0
        seg_w = self._seg_width()

        track = QPainterPath()
        track.addRoundedRect(rect, radius, radius)
        painter.fillPath(track, QColor(TRACK_BG))

        if self._hover >= 0:
            hover_rect = QRectF(self._hover * seg_w, 0, seg_w, rect.height())
            painter.save()
            painter.setClipPath(track)
            painter.fillRect(hover_rect, QColor(HOVER_BG))
            painter.restore()

        thumb_w = seg_w - THUMB_PAD * 2
        thumb_h = THUMB_HEIGHT
        thumb_top = (rect.height() - thumb_h) / 2.0
        thumb = QRectF(self._index * seg_w + THUMB_PAD, thumb_top, thumb_w, thumb_h)
        painter.setPen(QColor(THUMB_BORDER))
        painter.setBrush(QColor(THUMB_BG))
        corner = thumb_h * 0.5
        painter.drawRoundedRect(thumb, corner, corner)

        active = INDEX_BY_MODE.get(self._mode, 1)
        for i in range(len(SEGMENTS)):
            pixmap = self._icons_active[i] if i == active else self._icons_idle[i]
            x = i * seg_w + (seg_w - pixmap.width()) / 2.0
            y = thumb_top + (thumb_h - pixmap.height()) / 2.0 + ICON_Y_OFFSET
            painter.drawPixmap(int(round(x)), int(round(y)), pixmap)

        painter.end()

    # -- interaction -----------------------------------------------------
    def _index_at(self, x: float) -> int:
        seg_w = self._seg_width()
        return max(0, min(len(SEGMENTS) - 1, int(x // seg_w)))

    def mouseMoveEvent(self, event) -> None:
        hover = self._index_at(event.position().x())
        if hover != self._hover:
            self._hover = hover
            self.update()

    def leaveEvent(self, event) -> None:
        self._hover = -1
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        mode = SEGMENTS[self._index_at(event.position().x())][0]
        if mode != self._mode:
            self.set_mode(mode)
            self.modeChanged.emit(mode)
