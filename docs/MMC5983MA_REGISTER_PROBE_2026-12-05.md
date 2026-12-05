# MMC5983MA 寄存器写入协议 —— 实测记录与待 datasheet 确认清单

日期：2026-12-05
硬件：ESP32-C3-DevKitM-1（C3），SDA=GPIO5，SCL=GPIO6，100 kHz，地址 `0x30`
固件：`c3_mmc5983_test`（PlatformIO，Arduino framework）
目的：为 `measureSetReset()`（手动 SET/RESET 配对求加性零偏）确认寄存器写协议

> 本文只记录**实测到的字节**与**标注了强度的推断**。凡未标注为实测的，均为待确认假设。

---

## 1. 一句话结论

数据通路正常、Product ID 正确，但 **0x09–0x0D 的单字节读回恒定 `0x61`、burst 读回恒定 `0x10/0x11`，与写入值无关**；同时 `CTRL2=0x00` 的写入**似乎**能停住转换（STATUS bit0 由 `0x11` 变 `0x10` 且数据冻结）。**"写不进去"与"写进去了但读不回来"两种解释都与现有证据相容，必须靠 datasheet 判定。**

---

## 2. 实测事实（可直接复核）

### 2.1 器件识别与数据通路 —— 正常

| 项 | 实测 | 判读 |
|---|---|---|
| `0x2F` Product ID | `0x30` | 与 MMC5983MA 手册一致 |
| `0x00–0x06` 数据 | 随姿态变化（如 `82 29 87 EB 8A 49 D0` → `82 2B 87 F0 8A 43 5C`） | 18-bit 三轴数据正常 |
| `0x08` STATUS bit0 | 读 `0x11` / `0x10` 交替；写 `0x01` 后清零 | W1C 语义正常，`readSample()` 可用 |

### 2.2 全寄存器 burst 转储（两次，间隔 3 s，笔静止）

```
0x00: 7C 87 7B B1 77 B3 CC 00 10 10 10 10 10 10 F2 F2
0x10: 61 61 11 80 80 80 80 80 80 80 80 80 80 80 80 80
0x20: 0F 02 3F EE 36 2C 09 18 DB A0 2D 94 0C 02 8F 30
```

两次完全相同（笔静止 + 笔固连磁场占主导，数据本就不变，与 2026-12-05 磁场判别结论一致）。

按地址展开：

| 地址 | 值 | 备注 |
|---|---|---|
| 0x00–0x06 | `7C 87 7B B1 77 B3 CC` | 数据 |
| 0x07 | `00` | |
| 0x08 | `10` | STATUS（bit0=0，此刻无新转换） |
| 0x09 | `10` | 单字节读却给 `0x61` ← **矛盾点** |
| 0x0A | `10` | 同上 |
| 0x0B | `10` | 同上 |
| 0x0C | `10` | |
| 0x0D | `10` | |
| 0x0E | `F2` | |
| 0x0F | `F2` | |
| 0x10 | `61` | |
| 0x11 | `61` | |
| 0x12 | `11` | |
| 0x13–0x1F | `80` ×13 | |
| 0x20–0x2E | `0F 02 3F EE 36 2C 09 18 DB A0 2D 94 0C 02 8F` | |
| 0x2F | `30` | Product ID |

### 2.3 单字节写 → 单字节读回（全部 ACK，读回不变）

```
write CTRL2=0x11 -> ACK  readback=0x61
write CTRL2=0xBE -> ACK  readback=0x61
write CTRL2=0x00 -> ACK  readback=0x61
write CTRL1=0x01 -> ACK  readback=0x61
write CTRL1=0x00 -> ACK  readback=0x61
write CTRL0=0x61 -> ACK  readback=0x61
write CTRL0=0x20 -> ACK  readback=0x61
write CTRL0=0x08 -> ACK  readback=0x61
write CTRL0=0x00 -> ACK  readback=0x61
final  PID=0x30 STATUS=0x11 CTRL0=0x61 CTRL1=0x61 CTRL2=0x61
```

写 `0x08`（STATUS，W1C）也不生效。

### 2.4 burst 窗 0x08–0x0F：写入 0x0B/0x09/0x08 前后对比

```
baseline                0x08:11 0x09:11 0x0A:11 0x0B:11 0x0C:11 0x0D:11 0x0E:F2 0x0F:F2
after write 0x0B=0x5A   0x08:11 0x09:11 0x0A:11 0x0B:11 0x0C:11 0x0D:11 0x0E:F2 0x0F:F2
after write 0x09=0x41   0x08:11 0x09:11 0x0A:11 0x0B:11 0x0C:11 0x0D:11 0x0E:F2 0x0F:F2
after write 0x08=0x10   0x08:11 0x09:11 0x0A:11 0x0B:11 0x0C:11 0x0D:11 0x0E:F2 0x0F:F2
```

（注：此窗内 0x08 恒 `0x11`，与 2.2 的 `0x10` 不同，可能因该轮未做 W1C / 转换持续在跑。）

### 2.5 关键反例：写 `CTRL2=0x00` 似乎真的停住了转换

第一次逐位探测里：

```
power-on              STATUS=0x11  DATA=[82 29 87 EB 8A 49 D0]
after CMM stop        STATUS=0x10  DATA=[82 29 87 EB 8A 49 D0]   ← bit0 清了、数据冻结
CTRL0=0x08 +12ms      STATUS=0x10  DATA 不变
CTRL0=0x10 +12ms      STATUS=0x10  DATA 不变
...（CTRL0 各值都一样）
restored continuous   STATUS=0x11  DATA=[82 2B 87 F0 8A 43 5C]   ← 恢复后数据又变
```

**这是"写其实生效了、只是控制寄存器读不回来"的最强证据。** 若写完全无效，STATUS bit0 不该被 `CTRL2=0x00` 清掉并维持，恢复后也不该重新出现。

---

## 3. 推断（标注强度）

| # | 推断 | 强度 | 依据 |
|---|---|---|---|
| H1 | 控制寄存器**写入是生效的**，`0x61` 是**读路径**问题 | 中 | 2.5 的 STATUS/数据冻结-恢复行为 |
| H2 | 0x09–0x0B 不是 CTRL0/1/2，真实控制寄存器在别处 | 中 | 单字节 vs burst 读值不一致；0x0E/0x0F=`F2` 不像控制寄存器 |
| H3 | 该芯片是兼容/仿制件，寄存器映射与官方手册有差异 | 低–中 | PID 对得上不能排除仿制 |
| H4 | 写协议需要"先写地址、再写值"分两笔（带 STOP） | 低 | 当前实现是单笔 `[addr, reg, val]`；未验证 |
| H5 | 需要解锁序列（如先写某寄存器特定值）才能写控制寄存器 | 低 | 无证据，仅列备选 |

---

## 4. 需要 datasheet 回答的问题（按优先级）

1. **Internal Control 0/1/2 的确切地址与位定义**（含 SET / RESET / AUTO_SR_EN / TM_M / TM_T / INT_meas_done_en 各占哪一位）。
2. **控制寄存器是否可读**？若可读，读回值是否等于写入值？手册是否标注为 write-only？
3. **写寄存器的最小 I2C 事务格式**：`[addr+W, reg, val] + STOP` 是否足够？是否要求 `reg` 与 `val` 分两笔（各自 STOP）？
4. **SET / RESET 触发后，转换结果放在哪个寄存器**：数据寄存器 `0x00–0x06`，还是专用 offset 寄存器（`0x2A–0x2C` / `0x2D–0x2F`）？
5. **SET/RESET 后 done 标志**：STATUS bit0 是否会被置位？需要等多久（BW=01 时标称转换时间）？
6. **0x2A–0x2F 的定义**：是 X/Y/Z SET/RESET offset 寄存器，还是别的？
7. **是否存在写保护 / 需要 `SW_RST` 或特定 OTP 步骤**。
8. **上电默认配置**：CTRL0/1/2 的 default 值是多少？（当前 burst 读 0x09–0x0D 全 `0x10`，是否为默认？）

---

## 5. 拿到答案后的决策树

| 手册结论 | 动作 |
|---|---|
| 控制寄存器可读、写入应生效 | 修**读路径**（单字节 vs burst 不一致），`measureSetReset()` 可继续 |
| 控制寄存器 write-only | 改判定依据：不读回，改用 STATUS + 数据变化判断 SET/RESET 是否生效 |
| SET/RESET 结果在 offset 寄存器 | 改 `measureSetReset()` 从 `0x2A–0x2F` 取，而非 `0x00–0x06` |
| 需要分两笔写 | 改 `writeReg()` 为两次 `endTransmission(true)` |
| 需要解锁序列 | 按手册加解锁步骤 |
| 芯片为仿制/映射不同 | 按实测映射重写寄存器表，或换用官方驱动库（SparkFun）交叉验证 |

---

## 6. 不依赖这套寄存器的备选方案（零场屏蔽）

若 datasheet 仍无法解决，或不想改驱动：

- 把传感器（或整支笔）放入 **mu-metal 屏蔽盒**，测一次静态读数 → 该读数即加性零偏 `c`
- 优点：**不依赖任何控制寄存器**、不依赖环境场均匀性
- 缺点：需要屏蔽材料；只给常偏置，不给软磁/轴间耦合
- 与旋转采集的关系：零场法给 `c`，旋转法给椭球；两者可互相校验

---

## 7. 复现方式

```bat
cd /d "D:\项目\交互艺术\书法微更新\E-Brush-as-soft-actuator"
pio run -e c3_mmc5983_test -t upload --upload-port COM3
"C:\Program Files\Python312\python.exe" ..\.qwen\tmp\read_c3_serial.py COM3 20
```

探测源码：`src/mmc5983_test.cpp`（当前工作区版本为寄存器转储 / 写回读探针；仓库提交版 `6136574` 为上电一次性 offset 打印版）。