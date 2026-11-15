# 电量岛 · ChargeDock

一个安静的 Windows 外设电量工具：单个托盘图标，点击在屏幕右下角展开一张临时卡片，显示 **雷柏 VT3S 鼠标** 和 **VXE V87 键盘** 的电量与充电状态。

| 浅色 | 深色 |
| --- | --- |
| ![浅色界面](docs/preview-light.png) | ![深色界面](docs/preview-dark.png) |

![设置页](docs/preview-settings.png)

## 功能

- 单个托盘图标，左键展开/收起浮窗；不创建任务栏窗口。
- 两张设备卡片：百分比、充电状态、可选的低电量提醒。
- 鼠标、键盘各自独立开启提醒，阈值 1–99%，默认 20%。
- 设备休眠显示“等待唤醒”，不当作 0% 处理，也不触发提醒。
- 设备活动或重新连接、电脑从睡眠恢复时自动补读。
- 读取失败按 5、10、20、40、80、160、300 秒退避，只重试失败的设备。
- 可选的雷柏设备设置窗口：DPI 档位、当前档位和回报率直接写入鼠标。
- 内置简体中文、日语、英语、韩语，设置页即时切换。
- 浅色/深色跟随 Windows 应用主题；可选开机启动。
- 只在本机读取设备，无联网、无遥测、无上传。

## 支持设备

| 设备 | 接口 | 读取方式 |
| --- | --- | --- |
| 雷柏 VT3S（2.4G） | 接收器 `24AE:1411`；插线直连 `24AE:4611` | 监听接收器周期性发出的 0x07 遥测报文 |
| VXE V87（VGN，CompX 方案） | 2.4G 接收器 `320F:5088` | 发送只读电量查询命令 |

- 两台设备均在本机实测通过（鼠标 33%、键盘 84%）。
- 雷柏鼠标的报文由接收器主动发送，程序只监听、不发送任何命令，可与官方 A HUB 同时运行。
- 键盘只做电量查询，不修改灯光、按键、DPI 或其他设置。
- 未列出的型号不代表已支持；本程序不做通用设备识别，也没有蓝牙电量读取。

## 快速开始

### 直接运行打包好的程序

双击 `ChargeDock.exe` 即可，不需要安装 Python。再次运行只会唤出已有窗口，不会出现第二个图标。

设置保存在 `%LOCALAPPDATA%\ChargeDock\settings.json`，首次运行自动创建。启用开机启动后请保持 EXE 路径不变。

### 从源码运行

Windows 64 位，Python 3.11+：

```text
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python chargedock.py
```

### 打包 EXE

```text
.venv\Scripts\python -m pip install -r requirements-build.txt
.venv\Scripts\python -m PyInstaller --noconfirm ChargeDock.spec
```

生成的 `dist\ChargeDock.exe` 为单文件，包含 Python 与 Qt 运行库。

## 使用

- 左键托盘图标：展开或收起电量窗口。
- 点击窗口外、按 Esc 或超过设定时间：自动收起；鼠标停在窗口内时不会自动关闭。
- 右键托盘图标：打开设置、立即刷新、暂停提醒 30 分钟或退出。
- 每张卡片显示电量、充电/连接状态和这次读数的更新时间（刚刚更新、N 分钟前更新或 HH:MM 更新）。
- 窗口底部显示**下次自动刷新的倒计时**；读取进行中显示“正在更新…”。
- 设置立即保存；刷新间隔默认 60 秒，可调 30 秒、1 分钟、2 分钟、5 分钟。

## 设备设置（雷柏 VT3S）

托盘右键 → **设备设置**，打开鼠标参数面板。

![设备设置窗口](docs/device-settings.png)

- **DPI 档位**：最多 6 档，X/Y 轴分别设置（50–65535 DPI，步进 50）；可调整档位数量和当前档位，当前档位那一行会加粗。
- **回报率**：125 / 250 / 500 / 1000 / 2000 / 4000 / 8000 Hz。
- **高级信息**：静默高度、按键去抖、运动同步、休眠时间、纹波校正的原始寄存器值，目前只读，避免在含义未校准前误写。
- 保存时通过配置寄存器写入鼠标 EEPROM，写入后保持 800 ms 静默期，不需要 A HUB。
- 修改前请先唤醒鼠标；读取不到时会提示“设备没有响应配置读取”。DPI 和回报率都可以随时改回，不会影响电量读取。
- 设置保存在鼠标自身，换电脑后仍然生效，不写入本程序的设置文件。

## 电量读取原理

**雷柏 VT3S**：接收器约每 6 秒发送一帧 19 字节的 0x07 输入报文，第 9 字节为电量（0–100），第 8 字节含充电标志，同一报文还携带 DPI 与档位信息。程序打开对应 HID 接口后只做读取，不写设备；鼠标休眠时接收器停止发送，动一下鼠标报文就会恢复。

**VXE V87**：向 `320F:5088` 的 UsagePage `0xFF1C` / Usage `0x0092` 接口写入 `04 00 00 1A 06 …` 查询命令，回复第 9 字节为电量、第 10 字节为充电状态。写入内容固定，不涉及任何配置修改。

两种协议都要求报告缓冲区首字节为 Report ID（WebHID API 不包含该字节，因此网上的示例往往有 1 字节偏移）。

## 唤醒与重试

- 根据 Windows 原始输入（RAWINPUT）判断设备活动，只读取 `RAWINPUTHEADER`，不读取、保存或分析按键内容。
- 闲置 20 秒后的首次活动，或已知离线设备的首次活动，约 0.65 秒后补读电量。
- 连续操作不会不断刷新；重复通知会合并，正在读取时等完成后再补读。
- 读取失败后只重试到期的设备，退避到 300 秒上限；读取成功后恢复设置的正常刷新间隔。
- 鼠标或键盘的活动/重连通知只解除对应设备的退避；手动刷新和系统恢复立即查询两台设备。
- 打开窗口不会强制读取，直接显示上次读数及其更新时间；到点的自动刷新、手动刷新和唤醒补读照常进行。
- 判断依据是设备活动与系统通知，无法直接得知固件内部的睡眠状态。

## 低电量提醒

- 电量小于或等于阈值时显示一次 Windows 通知，不强行打开窗口。
- 同一次低电量状态不会每轮重复提醒；开始充电，或电量回升到阈值以上 5 个百分点后重新允许提醒。
- 充电中、未连接、无效电量和读取失败不会触发提醒。
- 提示音默认关闭，可在设置中开启；系统通知与勿扰设置仍由 Windows 控制。
- 程序重启后若设备仍处于低电量，会在首次成功读取后提醒一次。

## 稳定性与数据

- 界面进程不直接做 HID 读写。读取在独立子进程中运行，超过 12 秒结束本次读取并保留上次电量，标注“上次读取”。
- 每轮 HID 接口只枚举一次并共享结果，下一轮重新枚举，避免拔插后长期持有失效路径。
- 所有设备错误、重试时间与“上次读取”标记分别维护。
- 设置只写入 `%LOCALAPPDATA%\ChargeDock\settings.json`；读取过程的中间文件用完即删。
- 每台设备最近一次成功读数（电量、充电状态、时间）保存在 `%LOCALAPPDATA%\ChargeDock\last.json`，每次成功读取覆盖旧值。启动或读取失败时先显示这个值，并在卡片上标注它是多久以前读到的。

## 常见问题

**鼠标显示“等待唤醒”或“休眠”**
2.4G 接收器只在鼠标活动时发送电量报文。动一下鼠标再点刷新即可；这不代表鼠标没电或没连接。此时卡片会继续显示上次电量，并标注“N 分钟前更新”。

**为什么打开窗口时电量没有马上刷新？**
打开窗口只展示当前数据（附更新时间），不会额外触发一次读取，避免每次点开都要等设备回复；到点的自动刷新、手动点刷新按钮或设备唤醒仍会立即更新。

**和 A HUB 同时开会不会冲突？**
不会。本程序对雷柏接收器只读不写，A HUB 可以同时运行。

**显示的电量和 A HUB 差几个百分点**
电量取自接收器 0x07 报文的第 9 字节，两者刷新时机和换算可能略有差异，属正常范围；本机实测为 33%（A HUB 同期 36%）。

**键盘不回复**
先按一下键盘唤醒；若提示“无法写入查询命令”，请关闭可能占用该 HID 接口的程序（如键盘驱动软件）后重试。

**开机启动失效**
启用后移动或重命名了 EXE。重新在设置中关闭再开启一次即可写入新路径。

**改了设备名称/顺序/提醒**
见 [设备与提醒适配指南](ADAPTATION.md)；新增界面语言见 [语言接口说明](LOCALIZATION.md)。

## 已知限制

- 仅适配上表中的两款设备；其他型号、蓝牙设备、2.4G 通用接收器的多设备切换均未验证。
- 雷柏电量为接收器遥测值，可能与厂商软件显示相差几个百分点。
- 协议通信保持串行，避免同时向同一接收器发送命令。
- 唤醒判断基于 Windows 设备活动，无法直接读取固件睡眠状态。

## 开发

```text
chargedock.py        入口（--once、--snapshot、--smoke-test、--poll-key、--config-read/write）
core.py              设备定义、读取调度与设置
rapoo_proto.py       雷柏 0x07 遥测解析（只读）
rapoo_config.py      雷柏配置寄存器读写（DPI / 回报率）
config_ui.py         雷柏设备设置窗口
vgn_proto.py         VXE / CompX 电量查询（只读）
hid_win.py           上游 Windows HID 底层（SetupAPI + ctypes）
polling.py           逐设备退避
wake_monitor.py      RAWINPUT 设备活动检测
ui.py                托盘、浮窗、设置页
i18n.py / locales/   四国语言
startup.py           HKCU 开机启动
```

调试：

```text
python chargedock.py --once                      # 读取一次并输出 JSON
python chargedock.py --snapshot out.png          # 渲染界面截图
python chargedock.py --smoke-test out.json       # 托盘/唤醒/读取自检
```

测试（76 项，含界面与国际化）：

```text
python -m unittest discover -p "test_*.py" -v
```

测试范围与实机验证记录见 [VALIDATION.md](VALIDATION.md)，读取与打包优化见 [PERFORMANCE.md](PERFORMANCE.md)。

## 来源与致谢

本项目是个人适配版本，基于：

- [SgZincanya/ChargeDock](https://github.com/SgZincanya/ChargeDock)（本项目改造的上游）
- [yszyszysz233/2.4G-battery-viewer](https://github.com/yszyszysz233/2.4G-battery-viewer)（Windows HID 底层）

电量协议参考：

- 雷柏：[Ferris-echo/RazerBatteryTray](https://github.com/Ferris-echo/RazerBatteryTray)（含 rapoo-tray，MIT）
- VXE / CompX：VGN HUB 网页驱动与 [HaloBattery](https://github.com/HeyOkay/HaloBattery) 的 ATK V75X 条目

完整引用、固定版本链接和许可范围见 [ATTRIBUTION.md](ATTRIBUTION.md)、[LICENSING.md](LICENSING.md) 与 [THIRD_PARTY_NOTICES.txt](THIRD_PARTY_NOTICES.txt)。