# 2026-11 · 山羊与黄貂 · 水墨行旅主题

标题栏的仙鹤换成两位动物朋友：**山羊**与**黄貂**。一次数据采集被讲成它们的一段旅程（歇脚 → 醒来 → 上路 / 逆风 → 拾穗 → 到站 / 散落），
章节由真实的链路、采集质量和录制状态决定；两位角色以简约的水墨笔触写成（一笔贯通的背颈线、起笔与飞白、淡墨与淡赭点染），山野背景保留剪纸纸层；关节式动作与每秒 12 格的节奏不变。配色与其余动效保持不变，可在标题栏一键关闭。
说明、故事板与验证边界见 [docs/GUI_JOURNEY_THEME_CN.md](docs/GUI_JOURNEY_THEME_CN.md)。

---

# 2026-11 · C3 → Studio 直连（默认取消 S3 中继）

现在默认硬件方案为 **ESP32-C3（笔端传感器）→ BLE → 电脑 Studio（接收、时钟、Mahony、滤波、标定与录制）**。ESP32-S3 USB 中继仍作为可选兼容与 A/B 对照保留，不是正常运行的必需硬件。Wi-Fi 备用提供独立的 C3-PC 热点固件 `c3_wifi_pc`。

**从这里开始：** [C3 直连迁移与 Windows 烧录/验收说明](docs/C3_DIRECT_STUDIO_MIGRATION_CN.md)。在 Windows 先执行 `SETUP_STUDIO.ps1`，对 C3 烧录 `c3_ble`，然后运行 `RUN_STUDIO.bat`；Studio 默认扫描 `EBrush-C3`。旧 S3 使用 `RUN_STUDIO.bat --brush-transport serial --port COM7`（端口按实际修改）。

> 本次已做离线回归，但尚未验证真实 Windows BLE 适配器、MTU、相机同步误差与 ESP32 硬件编译。原有 README 下文的“C3 → S3 → PC”段落保留为 **历史兼容架构** 的资料，不再是默认安装说明。

---

# E-Brush Studio V1.3 · Agent 设备采集与工作流展示

E-Brush Studio 新增了经令牌授权的本机采集 API、独立 `.brlog` 录制启停、SHA-256 交接清单、质量门控、Agent 事件时间线以及本地紧急终止录制。通过 `workflow_id` 与 RC Studio V0.5 的研究工作流对应，原有设备、相机和标定由 E-Brush 统一管理。

**从这里开始：** [双 Studio Agent 工作流使用说明](docs/AGENT_WORKFLOW_QUICKSTART_CN.md)。C3 直连时执行 `START_AGENT_LIVE.ps1`（默认 BLE）；旧 S3 串口才需要 `-BrushTransport serial -BrushPort COM7`。仅体验布局时使用 `START_UI_PREVIEW.ps1`。首次启动会在 `runtime/agent_credentials.json` 创建本机授权信息，供 RC Studio 使用。

> 已完成模拟笔端与 RC 的 HTTP 工作流自动化联调。真实 COM、原生 PySide6 窗口和 Windows 多屏显示需在目标机器上验收。下文保留固件、传感器和原有实验平台的实施说明。

---

# E-Brush Studio V1.2 Learning

新增悬停全文帮助、F1 学习中心与新手实操课程。先阅读 [本轮使用与验收说明](LEARNING_GUIDE_CN.md)。

**本轮验证边界：已完成纯数据/状态机/回归测试，原生 Qt 与 Windows 实机验收仍待完成。**

---

以下保留原版本说明与启动信息。

# E-Brush C3 -> S3 wireless split, 2.0 (prototype)

**BLE is the default. Wi-Fi is a separate recovery firmware target, not a
simultaneously enabled second radio. There is no C3--S3 UART link.**

```
MMC5983MA / TMAG5273 I2C --+
                +-- ESP32-C3 (80 MHz, raw sensor packets, timestamps, no GUI)
LSM6DSR SPI ----+               |
                            BLE Notify (default)
                            or Wi-Fi UDP (fallback)
                                |
                                v
                         ESP32-S3 (central/AP)
                    CRC + frame gap + clock unwrap
                    quaternion + adaptive Hall/motion
                                |
                      S3 native USB-CDC / BRUSH-V1
                                |
                           e-Brush Studio
```

**MMC5983MA replacement:** see `docs/MMC5983MA_ADAPTATION_CN.md` for
correct wiring, full C3 + S3 flashing, 115200 serial diagnostic target
`c3_mmc5983_test`, 18-to-16 bit conversion, and recalibration precautions.

## Build and flash

Requires **PlatformIO**, a correctly wired ESP32-C3 DevKitM-1-compatible
board and an ESP32-S3 DevKitC-1-compatible board. Two devices, flashed
**separately**, with the correct port selected in PlatformIO.

Default, BLE:

```sh
pio run -e c3_ble
pio run -e s3_ble
pio run -e c3_ble -t upload --upload-port <C3_PORT>
pio run -e s3_ble -t upload --upload-port <S3_PORT>
```

If BLE throughput / RF range is insufficient, **flash both devices** to the
Wi-Fi backup pair; neither firmware attempts to enable both radio stacks:

```sh
pio run -e c3_wifi
pio run -e s3_wifi
pio run -e c3_wifi -t upload --upload-port <C3_PORT>
pio run -e s3_wifi -t upload --upload-port <S3_PORT>
```

For the Wi-Fi build replace the prototype AP password in
`include/node_config.h`, or pass the same
`-DEBRUSH_WIFI_PASSWORD='"<16+_char_unique_password>"'` compile-time flag
in **both** builds. Default prototype password is not production security.
The S3 is the SoftAP, the C3 a power-save station; UDP destination is
192.168.4.1:5568. BLE uses a single GATT notification characteristic with
CRC-protected application bundles; target ATT MTU is 247 bytes.

## IMPORTANT: C3 sensor wiring is NOT the S3 wiring

| Device | Pin | ESP32-C3 GPIO |
|--------|-----|----------------|
| MMC5983MA / TMAG5273 | SDA | 5 |
| MMC5983MA / TMAG5273 | SCL | 6 |
| MMC5983MA (I2C mode) | SPI_CS | tied HIGH to VDDIO/3.3V, not a C3 GPIO |
| MMC5983MA | INT | optional; GPIO7 reserved (polling used) |
| IMU LSM6DSR | SPI SCK | 4 |
| IMU LSM6DSR | SPI MOSI | 3 |
| IMU LSM6DSR | SPI MISO | 1 |
| IMU LSM6DSR | SPI CS | 0 |
| Both sensors | VCC, GND | regulated 3V3, GND |

These are the actual default values from `include/node_config.h` in this release,
not a reused older wiring diagram. Physical module labels vary: consult your
MMC5983MA breakout schematic; its `SPI_CS` must be HIGH for I²C.
Never copy the former ESP32-S3 pin numbers, especially GPIO12/13, onto a C3;
GPIO12--17 are tied to flash on common C3 modules. GPIO2, 8, 9 are boot
straps; GPIO18/19 may be used for USB. Verify the actual board pinout before
applying power. The C3 is the pen endpoint; the S3 stays off-pen.

## What runs on which board

C3 (low-energy side): 80 MHz CPU, either MMC5983MA (I²C 200Hz, auto SET/RESET)
or TMAG5273 (I²C continuous conversion with configurable 32x averaging),
LSM6DSR SPI 208 Hz ODR, monotonic microsecond timestamp,
sensor-age/status/retry flags, bounded 24-sample sender FIFO, up to four
raw samples per BLE notification / UDP datagram, periodic status metadata.
No serial debug loop, no large floating-point processing, no displays,
no Wi-Fi in BLE firmware and no BLE in Wi-Fi firmware.

S3 (high-energy side): radio central / access point, CRC check and discard
malformed packets, queue overrun/frame loss counters, 32-bit tick unwrap,
source clock mapping, six-axis Mahony pose, adaptive Hall/motion confidence,
original raw BRUSH-V1 DATA/HELLO/HEALTH/SYNC protocol over S3 **USB CDC**;
extra extension packets type `0x20` (processed motion) and `0x21` (link health).
The S3 may use a USB cable to the computer, but the C3--S3 hop is wireless.

Existing Studio V1 readers still receive the original raw DATA protocol.
`studio/wireless_studio_adapter.py` adds optional decoded extension channels.
`studio/accel_trail.py` provides translucent time-decaying trails; the
trajectory's calibrated 2D/3D position must come from an external pose mapper
/ camera tracker, NOT integrated raw acceleration. See
`studio/STUDIO_INTEGRATION.txt` for integration steps. **This upload includes the Studio source**, with a model-aware decoder for
MMC5983MA. Qt UI and real Windows hardware are not verified in this sandbox.

## Verification included / not included

```sh
sh tests/run_local_tests.sh
```

Local tests check 1--4 sample link bundles, metadata/CRC, malformed lengths,
32-bit tick rollover, adaptive filter validity and reset behavior, legacy
BRUSH-V1 host decoding, 0x20/0x21 decoding, trail fade, NaNs, timestamp
repeats and disconnect gaps. C3/S3 BLE and Wi-Fi firmware paths are syntax checked with mock
Arduino/NimBLE/Wi-Fi types using GCC; MMC 18-bit conversion, status W1C,
protocol compatibility and Studio unit conversion have additional tests.

**Not yet verified:** real PlatformIO cross-compilation, BLE pairing/MTU
negotiation/throughput on the boards, Wi-Fi power save on the boards, or
real battery current draw. PlatformIO and downloadable toolchains are not
available in this build sandbox; the local mock test is not a hardware build.
Original cabled Hall tests sometimes achieved only ~80 frames/s and had
I2C dropouts; nominal 200 Hz is a scheduling target, not a measured result.

## Battery / magnetic precautions

Power the pen via a protected Li-ion cell with a **proper regulated 3.3 V**
rail and adequate pulse-current capability. Do not connect a full 4.2 V cell
to the ESP32-C3 3V3 pin. Isolate RF module, battery ferromagnetic parts and
switching regulators from the magnetometer; keep I2C leads short and mechanically
restrained. Place a current meter / battery analyzer in the *C3* supply to
verify averaged current (idle/streaming/failed RF), peak brownout conditions,
Hall RMS noise, frame gaps and actual throughput. At 200 Hz the node cannot
stay in deep sleep. BLE TX-power starts at -6 dBm to save power but is not
suitable for every antenna and operating range; tune after measurements.

## Suggested test sequence (no UART C3--S3 tests)

1. Power and flash both boards individually; wire only the two local sensors
   to C3. The two boards should **not** be wired together.
2. Flash matching BLE images and let S3 connect automatically. Attach only
   S3's native USB to the computer, open the original BRUSH-V1 Studio reader.
3. Check `hall_valid`, `imu_valid`, actual `frame_id` / timestamp spacing,
   BLE negotiated MTU (require >60 to fit one sample), 0x21 frame gaps and
   per-sensor retry counters. Move/flex the pen gently.
4. Compare battery idle and streaming currents and Hall noise before/after
   BLE bursts. Validate power supply and cable strain independently.
5. Only if BLE remains bottlenecked, flash the **matching** C3+S3 Wi-Fi
   backup images; re-check frame gaps, Hall noise and battery demand.

## Protocol details

See `docs/PROTOCOL.md`. All radio packets have application CRC16, a packet
sequence number, sample count and C3 timestamps. S3 validates before acting
on any data; lost samples are flagged, never silently interpolated.


## E-Brush Studio Material 3 UI V1.1

The native PySide6 UI now includes six navigation sections, a passive BRUSH-V1
acquisition-quality dashboard, a calibration stepper, an Agent audit view, and
explicit **read-only** RC Studio status/manifest handoff. E-Brush neither trains
RC networks nor writes RC Studio experiments or owns its port 8766.

See `docs/EBRUSH_MATERIAL3_UI_AND_RC_BOUNDARY_V1_1_CN.md` for Chinese instructions,
limitations and module ownership. Logic tests (no Qt or hardware required):

```sh
python -m unittest discover -s studio/tests -p test_research_ui_contracts.py -v
```
