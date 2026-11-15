"""Rapoo VT3S settings window: DPI stages, active stage and polling rate.

HID access always happens in the child process (same rule as battery polling),
so this module only edits JSON and starts chargedock.py --config-read/write.
"""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, Qt, QTimer, Signal
from PySide6.QtWidgets import (QApplication, QComboBox, QFrame, QGridLayout, QHBoxLayout,
                               QLabel, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from icons import app_icon
from i18n import tr
from rapoo_config import MAX_STAGES, POLL_CODES

POLLING_CHOICES = (125, 250, 500, 1000, 2000, 4000, 8000)


class ConfigWorker(QObject):
    done = Signal(dict)

    def __init__(self, data_dir: Path):
        super().__init__()
        self.data_dir = data_dir
        self.process = QProcess(self)
        self.process.finished.connect(self.finished)
        self.path: Path | None = None
        self.active = False

    def start(self, payload: dict | None = None) -> bool:
        if self.active:
            return False
        self.active = True
        self.path = self.data_dir / f"config-{uuid.uuid4().hex}.json"
        args = ["--config-write" if payload is not None else "--config-read", str(self.path)]
        if payload is not None:
            self.path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        if not getattr(sys, "frozen", False):
            args.insert(0, str(Path(__file__).with_name("chargedock.py")))
        self.process.start(sys.executable, args)
        QTimer.singleShot(15000, self.timeout)
        return True

    def timeout(self):
        if self.active:
            self.process.kill()

    def finished(self, *args):
        if not self.active:
            return
        self.active = False
        try:
            result = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            result = {"ok": False, "error": tr("读取失败"), "config": None}
        finally:
            if self.path:
                self.path.unlink(missing_ok=True)
        self.done.emit(result)


class DeviceSettings(QWidget):
    def __init__(self, controller):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.controller = controller
        self.colors = controller.panel.colors
        self.setObjectName("settingsShell")
        self.setWindowIcon(app_icon())
        self.setWindowTitle(tr("设备设置"))
        self.setMinimumWidth(520)
        self.worker = ConfigWorker(controller.data_dir)
        self.worker.done.connect(self.receive)
        self.state: dict | None = None
        self.last_action = "read"

        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        shell = QFrame()
        shell.setObjectName("settingsCard")
        outer.addWidget(shell)
        body = QVBoxLayout(shell)
        body.setContentsMargins(22, 18, 22, 16)
        body.setSpacing(12)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(1)
        self.heading = QLabel(tr("雷柏 VT3S 设置"))
        self.heading.setObjectName("settingsHeading")
        self.tagline = QLabel(tr("DPI、回报率等参数直接写入鼠标"))
        self.tagline.setObjectName("settingsCaption")
        titles.addWidget(self.heading)
        titles.addWidget(self.tagline)
        header.addLayout(titles, 1)
        close = QPushButton("✕")
        close.setObjectName("settingsClose")
        close.setFixedSize(28, 28)
        close.clicked.connect(self.hide)
        header.addWidget(close)
        body.addLayout(header)

        # DPI stages -----------------------------------------------------
        body.addWidget(self._caption(tr("DPI 档位")))
        card = QFrame()
        card.setObjectName("settingsRow")
        grid = QGridLayout(card)
        grid.setContentsMargins(14, 12, 14, 12)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        head = (tr("档位"), tr("X 轴"), tr("Y 轴"))
        for column, text in enumerate(head):
            label = QLabel(text)
            label.setObjectName("settingsCaption")
            grid.addWidget(label, 0, column)
        self.x_boxes, self.y_boxes = [], []
        for row in range(MAX_STAGES):
            number = QLabel(str(row + 1))
            number.setObjectName("settingsCaption")
            grid.addWidget(number, row + 1, 0)
            for column, store in ((1, self.x_boxes), (2, self.y_boxes)):
                box = QSpinBox()
                box.setRange(50, 65535)
                box.setSingleStep(50)
                box.setSuffix(" DPI")
                box.setMinimumWidth(132)
                store.append(box)
                grid.addWidget(box, row + 1, column)
        grid.setColumnStretch(3, 1)
        body.addWidget(card)

        tuning = QHBoxLayout()
        tuning.setSpacing(12)
        tuning.addWidget(self._caption(tr("档位数量")))
        self.count = QSpinBox()
        self.count.setRange(1, MAX_STAGES)
        self.count.valueChanged.connect(self.sync_count)
        tuning.addWidget(self.count)
        tuning.addSpacing(12)
        tuning.addWidget(self._caption(tr("当前档位")))
        self.active = QComboBox()
        self.active.currentIndexChanged.connect(self.sync_active)
        tuning.addWidget(self.active)
        tuning.addSpacing(12)
        tuning.addWidget(self._caption(tr("回报率")))
        self.polling = QComboBox()
        for hz in POLLING_CHOICES:
            self.polling.addItem(f"{hz} Hz", hz)
        tuning.addWidget(self.polling)
        tuning.addStretch(1)
        body.addLayout(tuning)

        # Advanced read-only --------------------------------------------
        body.addWidget(self._caption(tr("高级信息（只读）")))
        self.advanced = QLabel("")
        self.advanced.setObjectName("settingsCaption")
        self.advanced.setWordWrap(True)
        body.addWidget(self.advanced)
        note = QLabel(tr("这些寄存器值尚未校准，暂时只读；确认含义后再开放写入。"))
        note.setObjectName("settingsCaption")
        note.setWordWrap(True)
        body.addWidget(note)

        footer = QHBoxLayout()
        self.status = QLabel("")
        self.status.setObjectName("settingsCaption")
        footer.addWidget(self.status, 1)
        self.refresh_button = QPushButton(tr("重新读取"))
        self.save_button = QPushButton(tr("保存到鼠标"))
        self.save_button.setObjectName("primary")
        self.refresh_button.clicked.connect(self.reload)
        self.save_button.clicked.connect(self.save)
        footer.addWidget(self.refresh_button)
        footer.addWidget(self.save_button)
        body.addLayout(footer)

        self.apply_theme()
        self.reload()

    def _caption(self, text):
        label = QLabel(text)
        label.setObjectName("settingsCaption")
        return label

    # -- state -----------------------------------------------------------
    def sync_count(self, value):
        for index, (x_box, y_box) in enumerate(zip(self.x_boxes, self.y_boxes)):
            enabled = index < value
            x_box.setEnabled(enabled)
            y_box.setEnabled(enabled)
        while self.active.count() > value:
            self.active.removeItem(self.active.count() - 1)
        while self.active.count() < value:
            self.active.addItem(tr("第 {n} 档", n=self.active.count() + 1), self.active.count())

    def sync_active(self, index):
        if index < 0:
            return
        for row, (x_box, y_box) in enumerate(zip(self.x_boxes, self.y_boxes)):
            active = row == index
            x_box.setStyleSheet(f"font-weight: {'600' if active else '400'};")
            y_box.setStyleSheet(f"font-weight: {'600' if active else '400'};")

    def apply_theme(self):
        c = self.colors
        self.setStyleSheet(f"""
            #settingsShell {{ background: transparent; }}
            #settingsCard {{ background: {c['bg']}; border: 1px solid {c['line']}; border-radius: 16px; }}
            #settingsHeading {{ color: {c['text']}; font-size: 20px; font-weight: 600; }}
            #settingsCaption {{ color: {c['muted']}; font-size: 12px; }}
            #settingsClose {{ color: {c['muted']}; background: transparent; border: 0; font-size: 15px; }}
            #settingsClose:hover {{ color: {c['text']}; }}
            #settingsRow {{ background: {c['card']}; border: 0; border-radius: 12px; }}
            QLabel {{ color: {c['text']}; }}
            QSpinBox, QComboBox {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['line']};
                                   border-radius: 8px; padding: 4px 8px; min-height: 22px; }}
            QSpinBox:disabled {{ color: {c['muted']}; }}
            QPushButton {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['line']};
                           border-radius: 10px; padding: 7px 14px; }}
            QPushButton:hover {{ background: {c['hover']}; }}
            QPushButton:disabled {{ color: {c['muted']}; }}
            QPushButton#primary {{ background: {c['accent']}; color: white; border: 0; }}
            QPushButton#primary:hover {{ background: {c['tint']}; color: {c['text']}; }}
        """)

    def show_near_panel(self):
        self.apply_theme()
        self.adjustSize()
        panel = self.controller.panel
        screen = panel.screen() or QApplication.primaryScreen()
        room = screen.availableGeometry() if screen else None
        if room:
            anchor = panel.geometry() if panel.isVisible() else room
            x = min(max(room.left() + 8, anchor.center().x() - self.width() // 2),
                    room.right() - self.width() - 8)
            y = min(max(room.top() + 8, anchor.center().y() - self.height() // 2),
                    room.bottom() - self.height() - 8)
            self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()

    # -- worker ----------------------------------------------------------
    def reload(self):
        if self.worker.active:
            return
        self.status.setText(tr("正在读取设置…"))
        self.last_action = "read"
        self._set_enabled(False)
        self.worker.start(None)

    def save(self):
        if self.worker.active:
            return
        count = self.count.value()
        stages_x = [self.x_boxes[i].value() for i in range(count)]
        stages_y = [self.y_boxes[i].value() for i in range(count)]
        payload = {"stages_x": stages_x, "stages_y": stages_y,
                   "active": max(0, self.active.currentIndex()),
                   "polling": self.polling.currentData()}
        self.status.setText(tr("正在写入…"))
        self.last_action = "write"
        self._set_enabled(False)
        self.worker.start(payload)

    def _set_enabled(self, enabled):
        for box in self.x_boxes + self.y_boxes:
            box.setEnabled(enabled)
        self.count.setEnabled(enabled)
        self.active.setEnabled(enabled)
        self.polling.setEnabled(enabled)
        self.save_button.setEnabled(enabled)
        self.refresh_button.setEnabled(enabled)
        if enabled:
            self.sync_count(self.count.value())

    def receive(self, result):
        self._set_enabled(True)
        if not result.get("ok") or not result.get("config"):
            self.status.setText(tr("读取失败：") + str(result.get("error") or ""))
            return
        config = result["config"]
        self.state = config
        stages_x = list(config.get("stages_x") or [])
        stages_y = list(config.get("stages_y") or stages_x)
        count = max(1, min(MAX_STAGES, len(stages_x)))
        self.count.setValue(count)
        self.sync_count(count)
        for index in range(MAX_STAGES):
            self.x_boxes[index].setValue(stages_x[index] if index < len(stages_x) else 50)
            self.y_boxes[index].setValue(stages_y[index] if index < len(stages_y) else 50)
        self.active.setCurrentIndex(max(0, min(count - 1, int(config.get("active") or 0))))
        polling = config.get("polling")
        position = self.polling.findData(polling)
        self.polling.setCurrentIndex(position if position >= 0 else 0)
        sync = tr("开") if config.get("motion_sync") else tr("关")
        self.advanced.setText(
            f"{tr('静默高度原始值')} {config.get('lod')}　·　"
            f"{tr('按键去抖原始值')} {config.get('debounce')}　·　"
            f"{tr('运动同步')} {sync}　·　"
            f"{tr('休眠时间原始值')} {config.get('sleep')}　·　"
            f"{tr('纹波校正原始值')} {config.get('ripple')}")
        self.status.setText(tr("已写入鼠标") if self.last_action == "write" else tr("已从鼠标读取"))

    def closeEvent(self, event):
        self.hide()
        event.ignore()