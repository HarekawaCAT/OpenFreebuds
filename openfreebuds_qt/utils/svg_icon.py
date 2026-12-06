"""SVG icon rendering helpers.

Upstream ships battery / ANC artwork as pre-rendered PNGs, one file per
look. Rendering SVG instead lets a single monochrome asset follow the
active theme, and keeps edges crisp at any DPI scale.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer


def render_svg(path: "Path | str", size: int, color: Optional[str] = None,
               keep_aspect: bool = True) -> QPixmap:
    """Render an SVG file into a transparent QPixmap of ``size`` x ``size``.

    Passing ``color`` recolors the whole result to that flat tint, which is
    how a monochrome asset follows the palette (white on a dark accent, grey
    when disabled, and so on).

    ``keep_aspect`` fits the artwork inside the box instead of stretching it.
    OpenFreebuds' ANC glyphs are notably taller than they are wide
    (53.9 x 90.2), so squashing them into a square button would deform them.
    """
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)

    renderer = QSvgRenderer(str(path))
    if not renderer.isValid():
        return pixmap

    target = QRectF(0, 0, size, size)
    if keep_aspect:
        natural = renderer.defaultSize()
        if natural.isValid() and natural.width() > 0 and natural.height() > 0:
            scale = min(size / natural.width(), size / natural.height())
            w = natural.width() * scale
            h = natural.height() * scale
            target = QRectF((size - w) / 2.0, (size - h) / 2.0, w, h)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    renderer.render(painter, target)

    if color is not None:
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(pixmap.rect(), QColor(color))

    painter.end()
    return pixmap


def render_svg_icon(path: "Path | str", size: int, color: Optional[str] = None):
    """Same as :func:`render_svg` but returns a QIcon (buttons/actions)."""
    from PyQt6.QtGui import QIcon

    return QIcon(render_svg(path, size, color))
