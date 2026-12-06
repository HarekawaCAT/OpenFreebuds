import asyncio
from typing import Optional

from PyQt6.QtCore import pyqtSlot
from PyQt6.QtGui import QColor, QIcon
from PyQt6.QtWidgets import QApplication
from qasync import asyncSlot

from openfreebuds import OfbEventKind, IOpenFreebuds
from openfreebuds.utils import reverse_dict
from openfreebuds_qt.constants import ASSETS_PATH
from openfreebuds_qt.app.widget.anc_segment import OfbAncSegment
from openfreebuds_qt.designer.main_window import Ui_OfbMainWindowDesign
from openfreebuds_qt.generic import IOfbQtApplication
from openfreebuds_qt.qt_i18n import get_anc_level_names
from openfreebuds_qt.utils import OfbCoreEvent, blocked_signals
from openfreebuds_qt.utils.svg_icon import render_svg


class OfbQtDeviceControlViewHelper:
    def __init__(self, ctx: IOfbQtApplication, ui: Ui_OfbMainWindowDesign):
        self.ui = ui
        self.ctx = ctx
        self.ofb = ctx.ofb
        self._task: Optional[asyncio.Task] = None

        self.anc_level_option_names = get_anc_level_names()
        
        # Battery glyphs are decorative; a soft slate keeps them from
        # competing with the percentage numbers beside them.
        icon_color = "#8f98a6"
        icon_root = ASSETS_PATH / "icon" / "main_window"

        # Battery glyphs are monochrome, so they follow the theme's text colour.
        icon_batt_l = render_svg(icon_root / "batt_l.svg", 16, icon_color)
        icon_batt_r = render_svg(icon_root / "batt_r.svg", 16, icon_color)
        icon_batt_c = render_svg(icon_root / "batt_c.svg", 16, icon_color)

        # ANC glyphs carry their own state colouring (the "off" asset paints a
        # grey outer ring), so they render as authored instead of being tinted.
        # They are portrait artwork inside a square 48px slot; render_svg keeps
        # the aspect ratio and centres them.
        anc_icons = {
            "anc_awr": QIcon(render_svg(icon_root / "anc_awr.svg", 48)),
            "anc_off": QIcon(render_svg(icon_root / "anc_off.svg", 48)),
            "anc_on": QIcon(render_svg(icon_root / "anc_on.svg", 48)),
        }

        # Swap the three stock toggles for a single animated segment control.
        # The stock buttons stay alive (the rest of this class and the palette
        # logic still reference them) but leave the layout entirely.
        self.anc_segment: Optional[OfbAncSegment] = None
        anc_layout = self.ui.anc_root.layout()
        if anc_layout is not None:
            for button in (self.ui.anc_on, self.ui.anc_off, self.ui.anc_awr):
                anc_layout.removeWidget(button)
                button.setVisible(False)
            self.anc_segment = OfbAncSegment(self.ui.anc_root)
            self.anc_segment.modeChanged.connect(self._on_anc_segment)
            anc_layout.addWidget(self.anc_segment)
        else:
            self.ui.anc_awr.setIcon(anc_icons["anc_awr"])
            self.ui.anc_off.setIcon(anc_icons["anc_off"])
            self.ui.anc_on.setIcon(anc_icons["anc_on"])

        self.ui.batt_l_icon.setPixmap(icon_batt_l)
        self.ui.batt_r_icon.setPixmap(icon_batt_r)
        self.ui.batt_c_icon.setPixmap(icon_batt_c)
        self.ui.anc_on.clicked.connect(self.set_anc_on)
        self.ui.anc_off.clicked.connect(self.set_anc_off)
        self.ui.anc_awr.clicked.connect(self.set_anc_awr)
        self.ui.anc_level.currentTextChanged.connect(self.set_anc_level)
        self.ui.control_root.setVisible(False)

    def set_anc_level(self, value):
        code = reverse_dict(self.anc_level_option_names).get(value)
        self._task = asyncio.create_task(
            self.ofb.set_property("anc", "level", code)
        )

    def set_anc_off(self):
        self._task = asyncio.create_task(
            self.ofb.set_property("anc", "mode", "normal")
        )

    def set_anc_on(self):
        self._task = asyncio.create_task(
            self.ofb.set_property("anc", "mode", "cancellation")
        )

    def set_anc_awr(self):
        self._task = asyncio.create_task(
            self.ofb.set_property("anc", "mode", "awareness")
        )

    def _on_anc_segment(self, mode: str):
        if mode == "cancellation":
            self.set_anc_on()
        elif mode == "awareness":
            self.set_anc_awr()
        else:
            self.set_anc_off()

    async def update_ui(self, event: OfbCoreEvent):
        force_render = False

        if event.kind_match(OfbEventKind.STATE_CHANGED):
            state = await self.ofb.get_state()
            visible = state == IOpenFreebuds.STATE_CONNECTED
            self.ui.control_root.setVisible(visible)
            force_render = True

            title = "OpenFreebuds"
            if visible:
                title, _ = await self.ofb.get_device_tags()
            elif state == IOpenFreebuds.STATE_WAIT:
                title = QApplication.translate("OfbQtDeviceControlViewHelper", "Connecting…")
            self.ui.device_name_view.setText(title)

        if event.is_changed("battery", "") or force_render:
            battery = await self.ofb.get_property("battery")
            if battery is not None:
                await self._update_battery(battery)

        if event.is_changed("anc") or force_render:
            anc = await self.ofb.get_property("anc")
            self.ui.anc_root.setVisible(anc is not None)
            if anc is not None:
                await self._update_anc(anc)
            else:
                self.ui.anc_level.setVisible(False)

    async def _update_anc(self, anc: dict):
        mode = anc["mode"]
        if self.anc_segment is not None:
            self.anc_segment.set_mode(mode)
        else:
            self.ui.anc_on.setChecked(mode == "cancellation")
            self.ui.anc_awr.setChecked(mode == "awareness")
            self.ui.anc_off.setChecked(mode == "normal")

        level = anc.get("level", None)
        self.ui.anc_level.setVisible(level is not None)
        if level is not None:
            options = anc["level_options"].split(",")
            with blocked_signals(self.ui.anc_level):
                self.ui.anc_level.clear()
                for opt_code in options:
                    self.ui.anc_level.addItem(self.anc_level_option_names.get(opt_code, str(opt_code)))
                self.ui.anc_level.setCurrentText(self.anc_level_option_names.get(level, str(level)))

    async def _update_battery(self, battery: dict):
        is_tws = "case" in battery
        self.ui.batt_l_root.setVisible(is_tws)
        self.ui.batt_r_root.setVisible(is_tws)
        self.ui.batt_l_text.setText(f'{battery.get("left", "--")}%')
        self.ui.batt_r_text.setText(f'{battery.get("right", "--")}%')
        self.ui.batt_c_text.setText(f'{battery.get("case" if is_tws else "global", "--")}%')
