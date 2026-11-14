# 来源与致谢

电量岛基于已有的 Windows HID 访问代码，增加雷柏 / VXE 电量协议、Qt 托盘界面、提醒及设备活动检测。下列项目是具体的代码来源或协议参考，并非本项目的作者、赞助方或官方支持方。

## 直接沿用的代码

### yszyszysz233 / 2.4G-battery-viewer

- 原项目：<https://github.com/yszyszysz233/2.4G-battery-viewer>
- 基准提交：[`f0e983e88900592237c7df9ae6b80b9dbeb3020b`](https://github.com/yszyszysz233/2.4G-battery-viewer/tree/f0e983e88900592237c7df9ae6b80b9dbeb3020b)
- 对应文件：[`hid_win.py`](https://github.com/yszyszysz233/2.4G-battery-viewer/blob/f0e983e88900592237c7df9ae6b80b9dbeb3020b/hid_win.py)，提供 Windows HID 枚举、能力查询和读写。
- 本仓库保留上游 Git 历史，以便核对来源和改动。
- 该基准提交未包含 LICENSE 文件。本仓库没有为上游代码新增或替换许可证；引用和保留历史不代表获得上游额外授权。

感谢原作者提供外设电量工具和纯 ctypes 的 Windows HID 实现。

## 电量协议参考

下列项目用于理解设备编号、接口、查询指令和回复字段。本项目使用 Python 实现协议，不直接引入相应的 C++ / C# 实现文件。

### Ferris-echo / RazerBatteryTray（含 rapoo-tray）

- 项目：<https://github.com/Ferris-echo/RazerBatteryTray>
- 参考文件：[RapooProtocol.cs](https://github.com/Ferris-echo/RazerBatteryTray/blob/main/src/Hardware/RapooProtocol.cs)、[RapooDeviceHelper.Status.cs](https://github.com/Ferris-echo/RazerBatteryTray/blob/main/src/Hardware/RapooDeviceHelper.Status.cs)
- 该项目的 RapooProtocol.cs 移植自 rapoo-tray（Copyright (c) 2026 Iris，MIT），完整许可见该仓库的 [docs/rapoo-tray-MIT.md](https://github.com/Ferris-echo/RazerBatteryTray/blob/main/docs/rapoo-tray-MIT.md)。
- 许可：MIT（rapoo-tray 部分）；本项目按相同报文布局用 Python 重新实现。
- 对应本项目实现：`rapoo_proto.py`。

### VGN HUB 网页驱动 / HaloBattery

- VGN HUB Web Driver：<https://drive.vgnlab.com.cn/#/>，电量查询命令与回复字段（reportId 4，命令 0x1A）。
- [HaloBattery](https://github.com/HeyOkay/HaloBattery)：ATK V75X 条目记录了同一 CompX 键盘协议的回复布局；VXE V87 与本机实测一致。
- 对应本项目实现：`vgn_proto.py`。

## 运行时与打包依赖

Python、PySide6 / Qt / Shiboken、PyInstaller 和 Microsoft Visual C++ 运行库的说明见 [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt)，附带的许可证文本位于 [licenses/](licenses/)。

## 图标与产品名称

`assets/app.svg` 是本项目制作的电量岛图标；`app.png` 和 `app.ico` 为其导出资源，界面符号在 `icons.py` 中绘制。雷柏、VGN、VXE 等产品名称仅用于标识兼容设备。
