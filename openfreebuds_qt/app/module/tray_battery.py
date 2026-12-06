from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QCheckBox, QColorDialog, QComboBox, QSpinBox, QFormLayout,
    QLabel, QPushButton, QVBoxLayout,
)
from qasync import asyncSlot

from openfreebuds import OfbEventKind
from openfreebuds_qt.app.module.common import OfbQtCommonModule
from openfreebuds_qt.config import OfbQtConfigParser
from openfreebuds_qt.tray.battery import battery_style
from openfreebuds_qt.utils import blocked_signals
from openfreebuds_qt.utils.async_dialog import run_dialog_async


# TODO: Use Qt Designer for layout instead of hardcoded Qt widgets
# TODO: Combine with all tray-related settings

class OfbQtTrayBatteryModule(OfbQtCommonModule):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.config = OfbQtConfigParser.get_instance()
        layout = QVBoxLayout(self)
        self.enabled = QCheckBox(self.tr("Show battery percentages in the system tray"))
        self.enabled.setChecked(self.config.get("ui", "tray_battery_percentages", False))
        layout.addWidget(self.enabled)
        form = QFormLayout()
        self.text_button = QPushButton()
        self.warn_button = QPushButton()
        self.low_button = QPushButton()
        form.addRow(self.tr("Text color"), self.text_button)
        form.addRow(self.tr("Color below 20%"), self.warn_button)
        form.addRow(self.tr("Color below 10%"), self.low_button)
        self.font_scale = QSpinBox()
        self.font_scale.setRange(50, 100)
        self.font_scale.setSuffix("%")
        self.font_scale.setSingleStep(5)
        form.addRow(self.tr("Text size (100% = largest that fits)"), self.font_scale)
        self.font_weight = QComboBox()
        self.font_weight.addItem(self.tr("Normal"), False)
        self.font_weight.addItem(self.tr("Bold"), True)
        form.addRow(self.tr("Font weight"), self.font_weight)
        layout.addLayout(form)
        self.transparent = QCheckBox(self.tr("Transparent background"))
        layout.addWidget(self.transparent)
        hint = QLabel(self.tr("Changes apply immediately. Icons appear when battery levels are available. "
                             "On Windows, check the hidden icons (^) menu and drag the icons onto the taskbar."))
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch()
        self.enabled.toggled.connect(self.on_enabled)
        self.transparent.toggled.connect(self.on_transparent)
        self.text_button.clicked.connect(self.on_text_color)
        self.warn_button.clicked.connect(self.on_warn_color)
        self.low_button.clicked.connect(self.on_low_color)
        self.font_scale.valueChanged.connect(self.on_font_scale)
        self.font_weight.currentIndexChanged.connect(self.on_font_weight)
        self.refresh_preview()

    def setting_key(self, name):
        # The tray now renders a single merged icon, so settings are shared
        # instead of per-component.
        return f"tray_battery_{name}"

    def color(self, key, fallback):
        value = self.config.get("ui", key, fallback)
        return value if isinstance(value, str) and QColor(value).isValid() else fallback

    def refresh_preview(self, *_):
        text, _background, transparent, scale, bold = battery_style(self.config, "")
        self.text_button.setText(text)
        self.warn_button.setText(self.config.get("ui", "tray_battery_warn_color", "#faad14"))
        self.low_button.setText(self.config.get("ui", "tray_battery_low_color", "#ff4d4f"))
        with blocked_signals(self.transparent):
            self.transparent.setChecked(bool(transparent))
        with blocked_signals(self.font_scale):
            self.font_scale.setValue(scale)
        with blocked_signals(self.font_weight):
            self.font_weight.setCurrentIndex(self.font_weight.findData(bold))

    async def save(self, key, value):
        self.config.set("ui", key, value)
        self.config.save()
        self.refresh_preview()
        await self.ofb.send_message(OfbEventKind.QT_SETTINGS_CHANGED)

    @asyncSlot(bool)
    async def on_enabled(self, value):
        await self.save("tray_battery_percentages", value)

    @asyncSlot(bool)
    async def on_transparent(self, value):
        await self.save(self.setting_key("transparent"), value)

    @asyncSlot(int)
    async def on_font_scale(self, value):
        await self.save(self.setting_key("font_scale"), value)

    @asyncSlot(int)
    async def on_font_weight(self, _index):
        await self.save(self.setting_key("bold"), self.font_weight.currentData())

    async def choose_color(self, key, fallback):
        dialog = QColorDialog(QColor(self.color(key, fallback)), self)
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        try:
            if await run_dialog_async(dialog):
                color = dialog.selectedColor()
                if color.isValid():
                    await self.save(key, color.name())
        finally:
            dialog.hide()
            dialog.deleteLater()

    @asyncSlot()
    async def on_text_color(self):
        await self.choose_color(self.setting_key("text_color"), self.text_button.text())

    @asyncSlot()
    async def on_warn_color(self):
        await self.choose_color(self.setting_key("warn_color"), self.warn_button.text())

    @asyncSlot()
    async def on_low_color(self):
        await self.choose_color(self.setting_key("low_color"), self.low_button.text())
