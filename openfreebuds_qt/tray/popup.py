"""Tray popup panel.

Clicking the tray battery icon opens this small panel instead of jumping
straight to the main window: battery levels, a quick ANC switch and a
settings shortcut in the top-right corner.
"""
from __future__ import annotations

import asyncio

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
    QWidget,
)
from PyQt6.QtGui import QIcon

from openfreebuds.utils.logger import create_logger
from openfreebuds_qt.app.widget.anc_segment import OfbAncSegment
from openfreebuds_qt.constants import ASSETS_PATH
from openfreebuds_qt.tray.battery import battery_levels
from openfreebuds_qt.utils import get_img_colored
from openfreebuds_qt.utils.svg_icon import render_svg

log = create_logger("OfbTrayPopup")

POPUP_WIDTH = 300
CARD_QSS = """
#popupCard {
    background: #ffffff;
    border: 1px solid #dfe3e8;
    border-radius: 12px;
}
"""


class OfbTrayPopup(QWidget):
    """Frameless, click-outside-to-dismiss panel anchored above the tray."""

    def __init__(self, ctx):
        super().__init__(
            None,
            # Qt.Popup dismisses itself the instant it loses focus, which makes
            # it flash for a frame when raised from a tray click. A Tool window
            # keeps it on screen and we close it explicitly on focus-out.
            Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint,
        )
        self.ctx = ctx
        self.ofb = ctx.ofb
        self._task = None

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(POPUP_WIDTH)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        card = QFrame()
        card.setObjectName("popupCard")
        card.setStyleSheet(CARD_QSS)
        root.addWidget(card)

        body = QVBoxLayout(card)
        body.setContentsMargins(16, 14, 16, 14)
        body.setSpacing(12)

        # -- header: device name + settings shortcut
        header = QHBoxLayout()
        header.setSpacing(8)
        self.title = QLabel("OpenFreebuds")
        self.title.setStyleSheet("font-size: 15px; font-weight: 600;")
        self.title.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        header.addWidget(self.title)
        header.addStretch(1)

        self.settings_button = QPushButton()
        self.settings_button.setFixedSize(26, 26)
        self.settings_button.setFlat(True)
        self.settings_button.setStyleSheet(
            "QPushButton { background: transparent; border: none; padding: 0; }"
            "QPushButton:hover { background: #eef1f6; border-radius: 6px; }"
            "QPushButton:pressed { background: #e3e8ef; border-radius: 6px; }"
        )
        self.settings_button.setToolTip(self.tr("Open settings"))
        # The stock asset is a white glyph on transparent; tint it so it reads
        # against the light card instead of vanishing into it.
        self.settings_button.setIcon(QIcon(
            get_img_colored("settings", (74, 82, 96), "icon/action", (18, 18))
        ))
        self.settings_button.setIconSize(QSize(18, 18))
        self.settings_button.clicked.connect(self._open_main_window)
        header.addWidget(self.settings_button)
        body.addLayout(header)

        # -- battery values, each paired with its glyph
        battery_row = QHBoxLayout()
        battery_row.setSpacing(0)
        self.battery_labels: dict[str, QLabel] = {}
        for key, caption in (
            ("left", self.tr("Left")),
            ("right", self.tr("Right")),
            ("case", self.tr("Charging case")),
        ):
            column = QVBoxLayout()
            column.setSpacing(2)
            line = QHBoxLayout()
            line.setSpacing(5)
            glyph = QLabel()
            glyph_path = ASSETS_PATH / "icon" / "main_window" / f"batt_{key[0]}.svg"
            if glyph_path.exists():
                glyph.setPixmap(render_svg(glyph_path, 22, "#8f98a6"))
            value = QLabel("--")
            value.setStyleSheet("font-size: 18px; font-weight: 600;")
            line.addStretch(1)
            line.addWidget(glyph)
            line.addWidget(value)
            line.addStretch(1)
            label = QLabel(caption)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet("color: #656d76; font-size: 11px;")
            column.addLayout(line)
            column.addWidget(label)
            battery_row.addLayout(column)
            self.battery_labels[key] = value
        body.addLayout(battery_row)

        # -- ANC switch (reuses the pill control from the main window)
        anc_caption = QLabel(self.tr("Noise control"))
        anc_caption.setStyleSheet("color: #656d76; font-size: 11px;")
        body.addWidget(anc_caption)
        self.anc = OfbAncSegment(card)
        self.anc.modeChanged.connect(self._on_anc_mode)
        body.addWidget(self.anc)

        # Thirds line up with the pill's three segments.
        anc_labels = QHBoxLayout()
        anc_labels.setSpacing(0)
        for text in (self.tr("Cancellation"), self.tr("Off"), self.tr("Transparency")):
            label = QLabel(text)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet("color: #656d76; font-size: 11px;")
            anc_labels.addWidget(label, 1)
        body.addLayout(anc_labels)
        body.addStretch(1)

    # ------------------------------------------------------------------
    def show_near_tray(self) -> None:
        screen = QApplication.primaryScreen()
        area = screen.availableGeometry()
        self.adjustSize()
        x = area.right() - self.width() - 12
        y = area.bottom() - self.height() - 12
        self.move(max(area.left(), x), max(area.top(), y))
        self.show()
        self.raise_()
        # A bare Qt.Popup can be dismissed immediately when it never gains
        # focus; activate it so click-outside works as expected.
        self.activateWindow()
        self.refresh()

    def refresh(self) -> None:
        if self._task is not None and not self._task.done():
            self._task.cancel()
        self._task = asyncio.create_task(self._refresh())

    async def _refresh(self) -> None:
        try:
            levels = battery_levels(await self.ofb.get_property("battery"))
            for key, label in self.battery_labels.items():
                label.setText(f"{levels[key]}%" if key in levels else "--")

            name, _ = await self.ofb.get_device_tags()
            if name:
                self.title.setText(name)

            anc = await self.ofb.get_property("anc")
            if isinstance(anc, dict) and anc.get("mode"):
                self.anc.set_mode(anc["mode"], animate=False)
        except Exception:
            log.exception("Failed to refresh tray popup")

    def _on_anc_mode(self, mode: str) -> None:
        asyncio.create_task(self.ofb.set_property("anc", "mode", mode))

    def _open_main_window(self) -> None:
        self.hide()
        window = self.ctx.main_window
        window.show()
        window.raise_()
        window.activateWindow()
