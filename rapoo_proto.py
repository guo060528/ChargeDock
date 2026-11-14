"""雷柏（Rapoo）2.4G 无线鼠标电量。

只监听设备自己周期性发出的 0x07 遥测报文，不向设备写入任何命令或设置。

报文布局（19 字节，Windows 缓冲区首字节为 Report ID）：
  [0]    0x07            Report ID
  [1]    0x10 / 0x20     模式，高半字节必须是其中之一
  [2]    0..5            当前 DPI 档位（从 0 开始）
  [3..4] DPI X（小端）
  [5..6] DPI Y（小端）
  [7]    充放电标志，bit1 置位表示正在充电
  [8]    电量百分比 0..100
  [9]    充电状态补充位（1 或 2 也表示充电）
  [17]   档位总数

协议参考（独立实现，MIT 许可）：
https://github.com/Ferris-echo/RazerBatteryTray/blob/main/src/Hardware/RapooProtocol.cs
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

import hid_win as hw

VID = 0x24AE
# 雷柏约定：有线直连的 PID = 无线 PID + 0x3200
PIDS = (0x1411, 0x4611)


@dataclass
class RapooReading:
    level: Optional[int] = None
    charging: bool = False
    detail: str = ""
    error: str = ""
    raw: bytes = b""


def parse_status(data: bytes) -> Optional[RapooReading]:
    """解析一条 0x07 遥测报文；不是电量报文时返回 None。"""
    if len(data) < 9 or data[0] != 0x07:
        return None
    if (data[1] & 0xF0) not in (0x10, 0x20) or data[2] >= 6:
        return None
    dpi_x = data[3] | (data[4] << 8)
    dpi_y = data[5] | (data[6] << 8)
    if dpi_x < 50 or dpi_y < 50:
        return None
    if data[8] > 100:
        return None
    charging = (data[7] & 0x02) != 0 or (len(data) > 9 and data[9] in (1, 2))
    return RapooReading(data[8], charging, raw=bytes(data))


def match_interface(iface: hw.HidInterface) -> bool:
    return (iface.vid == VID and iface.pid in PIDS and iface.usage_page == 0xFF00
            and iface.usage == 0x02 and iface.input_len >= 9)


def read_device(interfaces=None, timeout: float = 7.0) -> RapooReading:
    """等待下一条遥测报文。鼠标休眠时收不到报文，此时返回可重试的错误。

    接收器实测约每 6 秒发送一帧；窗口短于该间隔会把“还在等下一帧”误判成休眠，
    所以这里留出 7 秒，正好覆盖一个发送周期。
    """
    result = RapooReading()
    pending = list(hw.enumerate_hid() if interfaces is None else interfaces)
    targets = [iface for iface in pending if match_interface(iface)]
    if not targets:
        result.error = "未找到雷柏 2.4G 接收器，请检查鼠标接收器是否插好"
        return result
    for iface in targets:
        result.detail = f"{iface.vid_pid} · 雷柏 0x07 遥测"
        try:
            with hw.HidDevice(iface.path) as dev:
                deadline = time.monotonic() + timeout
                while time.monotonic() < deadline:
                    remain = deadline - time.monotonic()
                    data = dev.read_input(timeout_ms=max(1, min(250, int(remain * 1000))))
                    if not data:
                        continue
                    parsed = parse_status(data)
                    if parsed is not None and parsed.level is not None:
                        parsed.detail = result.detail
                        return parsed
        except OSError as exc:
            result.error = f"读取失败：{exc}"
            continue
    if not result.error:
        # 报文会随鼠标唤醒立刻重新出现；休眠时保持上一轮读数并提示唤醒。
        result.error = "鼠标休眠或未连接，请动一下鼠标后刷新"
    return result