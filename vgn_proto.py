"""VXE / VGN（CompX 方案）2.4G 键盘电量。

只发送电量查询命令，不更改灯光、按键或任何设置。

协议（VGN HUB 网页驱动 Wc 类，reportId=4）：
  发送 64 字节输出报文：04 00 00 1A 06 00 00 00 00...
    Windows 缓冲区首字节是 Report ID（WebHID 不含），因此整体比网页驱动多 1 字节。
  回复同样的 64 字节输入报文，要求 reply[0]==0x04 且 reply[3]==0x1A：
    reply[8] = 电量百分比
    reply[9] = 充电状态（1 或 2 表示正在充电）
  设备集合：UsagePage 0xFF1C / Usage 0x0092，64 字节 In/Out。

参考：HaloBattery 的 ATK V75X 条目（同一颗 CompX 键盘协议）与 VGN HUB 网页驱动。
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

import hid_win as hw

VID = 0x320F
PID = 0x5088
USAGE_PAGE = 0xFF1C
USAGE = 0x0092
REPORT_ID = 0x04
COMMAND = 0x1A
# 同一个 VID/PID 被多个键盘品牌共用，产品名里必须出现其中之一。
PRODUCT_HINTS = ("VXE", "VGN", "ATK")


@dataclass
class VgnReading:
    level: Optional[int] = None
    charging: bool = False
    detail: str = ""
    error: str = ""
    raw: bytes = b""


def parse_reply(reply: bytes) -> Optional[VgnReading]:
    if len(reply) < 10 or reply[0] != REPORT_ID or reply[3] != COMMAND:
        return None
    if reply[8] > 100:
        return None
    return VgnReading(reply[8], reply[9] in (1, 2), raw=bytes(reply))


def match_interface(iface: hw.HidInterface) -> bool:
    product = (iface.product or "").upper()
    return (iface.vid == VID and iface.pid == PID and iface.usage_page == USAGE_PAGE
            and iface.usage == USAGE and iface.input_len >= 10 and iface.output_len >= 8
            and any(hint in product for hint in PRODUCT_HINTS))


def build_request(length: int) -> bytes:
    return bytes((REPORT_ID, 0x00, 0x00, COMMAND, 0x06, 0x00, 0x00, 0x00)).ljust(length, b"\0")


def read_device(interfaces=None, timeout: float = 1.2) -> VgnReading:
    result = VgnReading()
    targets = [iface for iface in (hw.enumerate_hid() if interfaces is None else interfaces)
               if match_interface(iface)]
    if not targets:
        result.error = "未找到 VXE V87 2.4G 接收器，请检查键盘接收器是否插好"
        return result
    for iface in targets:
        result.detail = f"{iface.vid_pid} · CompX 0x1A 查询"
        try:
            with hw.HidDevice(iface.path, write=True) as dev:
                if not dev.write_access:
                    result.error = "无法写入查询命令，请关闭占用设备的程序后重试"
                    return result
                for _ in range(2):
                    dev.drain()
                    dev.write_output(build_request(iface.output_len), use_hidd=False)
                    deadline = time.monotonic() + timeout
                    while time.monotonic() < deadline:
                        remain = deadline - time.monotonic()
                        reply = dev.read_input(timeout_ms=max(1, min(200, int(remain * 1000))))
                        if not reply:
                            continue
                        parsed = parse_reply(reply)
                        if parsed is not None:
                            if parsed.level is None:
                                break
                            parsed.detail = result.detail
                            return parsed
            result.error = "键盘未回复，请按一下键盘唤醒后刷新"
        except OSError as exc:
            result.error = f"读取失败：{exc}"
            continue
    return result