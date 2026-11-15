"""Rapoo VT3S hardware settings over the AHUB EEPROM register channel.

The mouse exposes two vendor collections on VID 0x24AE:
  - Usage 0x0E, 33-byte Output report  : command channel (write access)
  - Usage 0x0F, 33-byte Feature report : replies     (opened read-only)

Every exchange is a 33-byte frame starting with report ID 0x06:
  read : 06 A5 A4 <len> <addr> <bank>
  write: 06 A5 A5 <len> <addr> <bank> 00 00 <payload...>
A read is answered by Feature report 0x08: [0]=0x01 ok, data at [4..];
[0]=0x02 means the mouse is busy with a wireless round-trip, retry.

Writes land in device EEPROM, so a successful write is kept by the mouse
itself and is followed by an 800 ms quiet period (vendor practice).
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import hid_win as hw

VID = 0x24AE
PIDS = (0x1411, 0x4611)
PAGE = 0xFF00
OUT_USAGE = 0x0E
FEAT_USAGE = 0x0F
BANK = 0x08

ADDR_POLLING = 0x80
ADDR_LOD = 0x84
ADDR_MOTION_SYNC = 0x85
ADDR_DPI_X = 0x88
ADDR_SLOT_COUNT = 0x96
ADDR_ACTIVE = 0x98
ADDR_DEBOUNCE = 0xC0
ADDR_SLEEP = 0xC2
ADDR_RIPPLE = 0xC3
ADDR_DPI_Y = 0xC8

POLL_CODES = {125: 0x08, 250: 0x04, 500: 0x02, 1000: 0x01,
              2000: 0x84, 4000: 0x82, 8000: 0x81}
POLL_RATES = {code: hz for hz, code in POLL_CODES.items()}
MAX_STAGES = 6
DPI_MIN, DPI_MAX = 50, 65535


class ConfigError(RuntimeError):
    pass


def encode_polling(hz: int) -> int:
    try:
        return POLL_CODES[int(hz)]
    except (KeyError, TypeError, ValueError):
        raise ConfigError(f"不支持的回报率：{hz}")


def decode_polling(code: int) -> int | None:
    return POLL_RATES.get(code)


def pack_stages(values) -> bytes:
    data = bytearray()
    for value in values:
        value = int(value)
        if not DPI_MIN <= value <= DPI_MAX:
            raise ConfigError(f"DPI 超出范围（{DPI_MIN}-{DPI_MAX}）：{value}")
        data += value.to_bytes(2, "little")
    return bytes(data)


def unpack_stages(data, count: int) -> list[int]:
    return [data[i] | (data[i + 1] << 8) for i in range(0, count * 2, 2)]


@dataclass
class ConfigState:
    stages_x: list[int] = field(default_factory=list)
    stages_y: list[int] = field(default_factory=list)
    active: int = 0
    polling: int | None = None
    lod: int = 0
    motion_sync: bool = False
    debounce: int = 0
    sleep: int = 0
    ripple: int = 0

    def as_dict(self) -> dict:
        return {"stages_x": self.stages_x, "stages_y": self.stages_y,
                "active": self.active, "polling": self.polling,
                "lod": self.lod, "motion_sync": self.motion_sync,
                "debounce": self.debounce, "sleep": self.sleep, "ripple": self.ripple}


def find_endpoints(interfaces=None) -> tuple:
    pending = list(hw.enumerate_hid() if interfaces is None else interfaces)
    out = next((i for i in pending if i.vid == VID and i.pid in PIDS
                and i.usage_page == PAGE and i.usage == OUT_USAGE and i.output_len >= 33), None)
    feat = next((i for i in pending if i.vid == VID and i.pid in PIDS
                 and i.usage_page == PAGE and i.usage == FEAT_USAGE and i.feature_len >= 33), None)
    if out is None or feat is None:
        raise ConfigError("未找到雷柏配置通道，请检查接收器是否插好")
    return out, feat


class ConfigDevice:
    def __init__(self, interfaces=None):
        out, feat = find_endpoints(interfaces)
        self.detail = f"{out.vid_pid} · 雷柏配置寄存器"
        self._out = hw.HidDevice(out.path, write=True)
        self._feat = hw.HidDevice(feat.path, write=False)

    def close(self):
        self._out.close()
        self._feat.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # -- register channel ------------------------------------------------
    def _read_register(self, addr: int, length: int) -> bytes:
        cmd = bytearray(33)
        cmd[0:6] = bytes((0x06, 0xA5, 0xA4, length, addr, BANK))
        self._out.write_output(bytes(cmd))
        for _ in range(6):
            time.sleep(0.015)
            try:
                reply = self._feat.get_feature_report(0x08, 33)
            except hw.HidError:
                continue
            if reply[0] == 0x01:
                return reply[4:4 + length]
            # 0x02: the mouse is busy relaying over 2.4G, try again.
        raise ConfigError("设备没有响应配置读取，请唤醒鼠标后重试")

    def _write_register(self, addr: int, payload: bytes) -> None:
        cmd = bytearray(33)
        cmd[0:8] = bytes((0x06, 0xA5, 0xA5, len(payload), addr, BANK, 0, 0))
        cmd[8:8 + len(payload)] = payload
        self._out.write_output(bytes(cmd))
        for _ in range(6):
            time.sleep(0.015)
            try:
                reply = self._feat.get_feature_report(0x08, 33)
            except hw.HidError:
                continue
            if reply[0] != 0x02:
                return
        raise ConfigError("设备没有确认配置写入，请唤醒鼠标后重试")

    def _read_byte(self, addr: int) -> int:
        return self._read_register(addr, 1)[0]

    # -- high level ------------------------------------------------------
    def read_config(self) -> ConfigState:
        slots = self._read_byte(ADDR_SLOT_COUNT)
        if not 1 <= slots <= MAX_STAGES:
            slots = MAX_STAGES
        state = ConfigState()
        state.stages_x = unpack_stages(self._read_register(ADDR_DPI_X, slots * 2), slots)
        state.stages_y = unpack_stages(self._read_register(ADDR_DPI_Y, slots * 2), slots)
        state.active = min(self._read_byte(ADDR_ACTIVE), slots - 1)
        state.polling = decode_polling(self._read_byte(ADDR_POLLING))
        state.lod = self._read_byte(ADDR_LOD)
        state.motion_sync = self._read_byte(ADDR_MOTION_SYNC) != 0
        state.debounce = self._read_byte(ADDR_DEBOUNCE)
        state.sleep = self._read_byte(ADDR_SLEEP)
        state.ripple = self._read_byte(ADDR_RIPPLE)
        return state

    def write_config(self, stages_x, stages_y, active: int, polling: int | None = None) -> None:
        stages_x = [int(v) for v in stages_x]
        stages_y = [int(v) for v in stages_y]
        count = len(stages_x)
        if not 1 <= count <= MAX_STAGES or len(stages_y) != count:
            raise ConfigError("档位数量必须为 1-6，且 X/Y 数量一致")
        if not 0 <= int(active) < count:
            raise ConfigError("当前档位超出范围")
        self._write_register(ADDR_DPI_X, pack_stages(stages_x))
        self._write_register(ADDR_DPI_Y, pack_stages(stages_y))
        # On the VT3S this register stores the stage count itself (1-6),
        # unlike the "count - 1" some other Rapoo firmwares use.
        self._write_register(ADDR_SLOT_COUNT, bytes((count,)))
        self._write_register(ADDR_ACTIVE, bytes((int(active),)))
        if polling is not None:
            self._write_register(ADDR_POLLING, bytes((encode_polling(polling),)))
        # The vendor app keeps the mouse quiet for 800 ms after an EEPROM write.
        time.sleep(0.8)


def _write_result(path: Path, payload: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    temporary.replace(path)


def read_to_file(path: Path) -> int:
    try:
        with ConfigDevice() as device:
            state = device.read_config()
        _write_result(path, {"ok": True, "error": "", "config": state.as_dict()})
        return 0
    except (ConfigError, OSError, hw.HidError) as exc:
        _write_result(path, {"ok": False, "error": str(exc), "config": None})
        return 1


def write_from_file(path: Path) -> int:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        with ConfigDevice() as device:
            device.write_config(payload.get("stages_x", []), payload.get("stages_y", []),
                                int(payload.get("active", 0)), payload.get("polling"))
            state = device.read_config()
        _write_result(path, {"ok": True, "error": "", "config": state.as_dict()})
        return 0
    except (ConfigError, OSError, ValueError, TypeError, hw.HidError) as exc:
        _write_result(path, {"ok": False, "error": str(exc), "config": None})
        return 1