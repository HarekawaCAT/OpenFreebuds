import asyncio
from typing import Optional

from PIL import ImageQt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QSystemTrayIcon
from qasync import asyncSlot

from openfreebuds import IOpenFreebuds, OfbEventKind
from openfreebuds.exceptions import OfbServerDeadError
from openfreebuds.utils.logger import create_logger
from openfreebuds_qt.config.main import OfbQtConfigParser
from openfreebuds_qt.generic import IOfbQtApplication
from openfreebuds_qt.generic import IOfbTrayIcon
from openfreebuds_qt.tray.menu import OfbQtTrayMenu
from openfreebuds_qt.tray.popup import OfbTrayPopup
from openfreebuds_qt.tray.battery import battery_levels, battery_style, percentage_icon, stacked_percentage_icon
from openfreebuds_qt.utils import OfbCoreEvent, qt_error_handler, create_tray_icon

try:
    from openfreebuds_qt.app.widget.low_battery_overlay import LowBatteryOverlay
except ImportError:
    LowBatteryOverlay = None

log = create_logger("OfbTrayIcon")

# Low-battery tinting: the digits themselves take the warning colour, which
# needs no extra badge and stays readable at tray size.
WARN_BATTERY_THRESHOLD = 20
WARN_BATTERY_COLOR = "#faad14"
LOW_BATTERY_THRESHOLD = 10
LOW_BATTERY_COLOR = "#ff4d4f"


class OfbTrayIcon(IOfbTrayIcon):
    """
    OpenFreebuds Tray icon implementation
    """

    def __init__(self, context: IOfbQtApplication):
        super().__init__(None)

        self._last_tooltip = ""

        # noinspection PyUnresolvedReferences
        self.activated.connect(self._on_click)

        self.ctx = context
        self.ofb = context.ofb
        self.config = OfbQtConfigParser.get_instance()

        self.ui_update_task: Optional[asyncio.Task] = None
        self._low_battery_overlay = None
        self._low_battery_alert_shown = {
            10: False,
            20: False,
        }
        self._low_battery_device_addr = ""
        self._battery_summary_device_addr = ""
        self._battery_summary_overlay_shown = False

        self.menu = OfbQtTrayMenu(self, self.ctx, self.ofb)
        self.setContextMenu(self.menu)
        self._battery_icons = {}
        self._battery_icon_values = {}
        self._popup: Optional[OfbTrayPopup] = None

    @asyncSlot(QSystemTrayIcon.ActivationReason)
    async def _on_click(self, reason):
        if (
            reason == self.ActivationReason.Trigger
            and await self.ofb.get_state() == self.ofb.STATE_CONNECTED
        ):
            async with qt_error_handler("OfbTrayIcon_OnClick", self.ctx):
                tray_shortcut = self.config.get("ui", "tray_shortcut", "next_mode")
                await self.ofb.run_shortcut(tray_shortcut)

    async def boot(self):
        """
        Will start UI update loop and perform other preparations on boot
        """
        async with qt_error_handler("OfbTrayIcon_Boot", self.ctx):
            if self.ui_update_task is None:
                self.ui_update_task = asyncio.create_task(self._update_loop())

            await self._update_ui(OfbCoreEvent(None))

    async def close(self):
        """
        Will stop UI update loop
        """
        for icon in self._battery_icons.values():
            icon.hide()
        if self.ui_update_task is not None:
            self.ui_update_task.cancel()
            await self.ui_update_task
            self.ui_update_task = None

    async def _update_ui(self, event: OfbCoreEvent):
        """
        UI update callback
        """

        state = await self.ofb.get_state()

        # Update icon
        icon = create_tray_icon(self.config.get_tray_icon_theme(),
                                state,
                                await self.ofb.get_property("battery", "global", 0),
                                await self.ofb.get_property("anc", "mode", "normal"))
        pixmap = QIcon(ImageQt.toqpixmap(icon))
        self.setIcon(pixmap)
        await self._update_battery_icons(state)

        # Update menu and tooltip
        if state == IOpenFreebuds.STATE_CONNECTED:
            self.setToolTip(await self._get_tooltip_text(event))
        elif state == IOpenFreebuds.STATE_WAIT:
            self.setToolTip(self.tr("OpenFreebuds: Connecting to device…"))
        else:
            self.setToolTip("OpenFreebuds")

        if state == IOpenFreebuds.STATE_CONNECTED:
            summary_shown = False
            if event.kind_match(OfbEventKind.STATE_CHANGED) or event.is_changed("battery", ""):
                summary_shown = await self._check_battery_summary_overlay()
            if event.is_changed("battery", "") and not summary_shown:
                await self._check_low_battery_overlay()
        else:
            self._reset_low_battery_alerts()
            self._reset_battery_summary_overlay()

        await self.menu.on_core_event(event, state)

    async def _update_battery_icons(self, state):
        levels = {}
        if state == IOpenFreebuds.STATE_CONNECTED and self.config.get(
            "ui", "tray_battery_percentages", False
        ):
            levels = battery_levels(await self.ofb.get_property("battery"))
        labels = {
            "left": self.tr("Left earbud"),
            "right": self.tr("Right earbud"),
            "case": self.tr("Charging case"),
        }

        # Single tray icon: left earbud on top, right earbud below, each
        # prefixed with L/R so the two rows are distinguishable. Falls back to
        # the case level when the buds report nothing.
        pair = [key for key in ("left", "right") if key in levels]
        values = [levels[key] for key in pair]
        # NB: not "labels" — that name already holds the tooltip dictionary.
        prefixes = [{"left": "L", "right": "R"}[key] for key in pair]
        if not values and "case" in levels:
            values = [levels["case"]]
            prefixes = ["C"]

        icon = self._battery_icons.get("stacked")
        if not values:
            if icon is not None:
                icon.hide()
            # Nothing to show: fall back to the headset icon so there is still
            # a tray entry to click.
            self.setVisible(True)
            return

        theme = self.config.get_tray_icon_theme()
        device_name, _ = await self.ofb.get_device_tags()
        # The icon sits directly on the taskbar, so keep it transparent and let
        # the configured text colour carry the digits.
        # Empty key: read the shared tray_battery_* settings only. Passing
        # "left" would let legacy per-component values win over what the
        # settings page now writes.
        text_color, _shared_bg, _transparent, font_scale, bold = battery_style(self.config, "")
        background_color = None

        # Tint the digits when the weakest component drops low. Deliberately
        # driven by the minimum, so a full left bud never masks a dying right.
        # Both colours are configurable from the Tray battery settings page.
        lowest = min(values)
        warn_color = self.config.get("ui", "tray_battery_warn_color", WARN_BATTERY_COLOR)
        low_color = self.config.get("ui", "tray_battery_low_color", LOW_BATTERY_COLOR)
        if lowest <= LOW_BATTERY_THRESHOLD:
            text_color = low_color
        elif lowest <= WARN_BATTERY_THRESHOLD:
            text_color = warn_color

        if icon is None:
            icon = QSystemTrayIcon(self)
            icon.setContextMenu(self.menu)
            icon.activated.connect(self._on_battery_click)
            self._battery_icons["stacked"] = icon

        appearance = (
            tuple(values), theme, text_color, background_color,
            font_scale, bold, tuple(prefixes),
        )
        if self._battery_icon_values.get("stacked") != appearance:
            icon.setIcon(stacked_percentage_icon(*appearance))
            self._battery_icon_values["stacked"] = appearance

        parts = [f"{labels[key]}: {levels[key]}%" for key in ("left", "right", "case") if key in levels]
        icon.setToolTip(f"{device_name} — " + ", ".join(parts))
        icon.show()

        # The battery icon already carries the same context menu and click
        # handler, so hide the headset icon to avoid two entries in the tray.
        self.setVisible(False)

    def show_popup(self):
        """Toggle the popup panel (tray click and automation share this)."""
        if self._popup is None:
            self._popup = OfbTrayPopup(self.ctx)
        if self._popup.isVisible():
            self._popup.hide()
        else:
            self._popup.show_near_tray()

    def _on_battery_click(self, reason):
        if reason != self.ActivationReason.Trigger:
            return
        self.show_popup()

    async def _get_tooltip_text(self, event: OfbCoreEvent):
        """
        Create tooltip text for tray icon
        """
        if event.is_changed("battery") or event.kind_match(OfbEventKind.DEVICE_CHANGED) or self._last_tooltip == "":
            device_name, _ = await self.ofb.get_device_tags()
            battery = await self.ofb.get_property("battery", "global", "--")
            self._last_tooltip = f"{device_name}: {battery}%"

        return self._last_tooltip

    async def _check_battery_summary_overlay(self):
        if not self.config.get("ui", "battery_overlay_on_connect", False):
            return False

        battery = await self.ofb.get_property("battery")
        if battery is None:
            return False

        device_name, device_addr = await self.ofb.get_device_tags()
        if device_addr != self._battery_summary_device_addr:
            self._battery_summary_device_addr = device_addr
            self._battery_summary_overlay_shown = False

        if self._battery_summary_overlay_shown:
            return False

        self._battery_summary_overlay_shown = True
        self._show_low_battery_overlay(device_name, battery, 0)
        return True

    async def _check_low_battery_overlay(self):
        if not self.config.get("ui", "low_battery_overlay", True):
            return

        battery = await self.ofb.get_property("battery")
        if battery is None:
            return

        device_name, device_addr = await self.ofb.get_device_tags()
        if device_addr != self._low_battery_device_addr:
            self._low_battery_device_addr = device_addr
            self._reset_low_battery_alerts()

        min_battery = self._get_min_battery_level(battery)
        if min_battery is None:
            return

        if min_battery > 25:
            self._low_battery_alert_shown[20] = False
        if min_battery > 15:
            self._low_battery_alert_shown[10] = False

        threshold = None
        if min_battery <= 10:
            threshold = 10
        elif min_battery <= 20:
            threshold = 20

        if threshold is None or self._low_battery_alert_shown[threshold]:
            return

        self._low_battery_alert_shown[threshold] = True
        self._show_low_battery_overlay(device_name, battery, threshold)

    def _show_low_battery_overlay(self, device_name: str, battery: dict, threshold: int):
        if LowBatteryOverlay is None:
            log.warning("Low battery overlay is not available")
            return

        try:
            if self._low_battery_overlay is not None:
                self._low_battery_overlay.close()

            overlay = LowBatteryOverlay(device_name, battery, threshold)
            overlay.destroyed.connect(lambda _=None, current=overlay: self._on_low_battery_overlay_destroyed(current))
            self._low_battery_overlay = overlay
            overlay.show_overlay()
        except Exception:
            log.exception("Failed to show low battery overlay")

    def _on_low_battery_overlay_destroyed(self, overlay):
        if self._low_battery_overlay is overlay:
            self._low_battery_overlay = None

    async def show_low_battery_overlay_preview(self):
        if await self.ofb.get_state() != IOpenFreebuds.STATE_CONNECTED:
            return

        device_name, _ = await self.ofb.get_device_tags()
        self._show_low_battery_overlay(
            device_name,
            {
                "left": 10,
                "right": 20,
                "case": 42,
            },
            10,
        )

    def _reset_low_battery_alerts(self):
        self._low_battery_alert_shown[10] = False
        self._low_battery_alert_shown[20] = False

    def _reset_battery_summary_overlay(self):
        self._battery_summary_device_addr = ""
        self._battery_summary_overlay_shown = False

    @staticmethod
    def _get_min_battery_level(battery: dict):
        levels = []
        for key in ("left", "right", "case", "global"):
            value = battery.get(key)
            if isinstance(value, bool):
                continue
            if isinstance(value, int):
                levels.append(value)
            elif isinstance(value, str) and value.isdigit():
                levels.append(int(value))

        if not levels:
            return None
        return min(levels)

    async def _update_loop(self):
        """
        Background task that will subscribe to core event bus and watch
        for changes to perform tray UI update when something changes.
        """

        async with qt_error_handler("OfbTrayIcon_EventLoop", self.ctx):
            member_id = await self.ofb.subscribe()
            log.info(f"Tray update loop started, member_id={member_id}")

            try:
                while True:
                    kind, *args = await self.ofb.wait_for_event(member_id)
                    event = OfbCoreEvent(kind, *args)

                    if event.kind_match(OfbEventKind.QT_BRING_SETTINGS_UP):
                        self.ctx.main_window.show()
                        self.ctx.main_window.activateWindow()

                    if event.kind_match(OfbEventKind.STATE_CHANGED) and args[0] == IOpenFreebuds.STATE_DESTROYED:
                        raise OfbServerDeadError("Server going to exit")

                    if event.kind_in([
                        OfbEventKind.STATE_CHANGED,
                        OfbEventKind.DEVICE_CHANGED,
                        OfbEventKind.QT_SETTINGS_CHANGED,
                        OfbEventKind.PROPERTY_CHANGED,
                    ]):
                        await self._update_ui(event)
            except asyncio.CancelledError:
                await self.ofb.unsubscribe(member_id)
            except OfbServerDeadError:
                log.info("Server is dead, exiting now…")
                self.ui_update_task = None
                await self.ctx.exit(1)
