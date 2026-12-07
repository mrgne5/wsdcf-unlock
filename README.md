# wsdcf-unlock

Decrypt DMM / FANZA `.wsdcf` (WebStream DRM) containers into a standard, playable **MP4** — fully offline, with no license key, no account, no quota and no network.

**Language:** [English](#english) · [简体中文](#简体中文)

---

## English

### How it works

```
 .wsdcf  ──►  official player opens the file
        ──►  content key is handed to WsLoader.exe
        ──►  key recovered from WsLoader memory (validated against "ftyp")
        ──►  AES-128-CBC decrypted offline  ──►  MP4 (no re-encode)
```

* **No key, no quota, no login** — never contacts any server.
* **Lossless** — the payload is decrypted, not transcoded (8K stays 8K).
* **Fast** — a 6 GB file takes ~2–3 minutes (disk-bound).
* **Self-cleaning** — the player and decryptor it spawns are terminated on exit, so the source file is never left locked.

### Requirements

| Item | Notes |
|---|---|
| Windows 10 / 11 x64 | |
| **DMM VR Player installed** | `%LOCALAPPDATA%\DMMVRPlayer\DMMVRPlayer_Windows.exe`. The content key only exists inside its `WsLoader.exe`. |
| Python 3.9+ *(source build only)* | `pip install cryptography` |

The player does **not** need to render video. A missing codec (e.g. VP9, error `0xC00D5212`) is fine — it only has to open the file.

### Usage

**Drag & drop** — drop a `.wsdcf` onto `wsdcf_unlock.exe`.

**Command line**

```bat
wsdcf_unlock.exe "D:\videos\ABC-123.wsdcf"
```

**Interactive** — double-click, then paste the path.

**Flags**

| Flag | Meaning |
|---|---|
| *(none)* | Full decrypt |
| `--probe` | Recover the key and locate the payload offset only — no decryption (a few seconds) |
| `--scan-only` | List running `WsLoader.exe` PIDs |

**Output** — `<same folder>\<same name>.mp4`, followed by an `ffprobe` summary (codec / resolution / fps / duration).

### What you will see

```
[1/5] Parsing container ...      envelope fields / title / candidate payload offsets
[2/5] Launching player ...       WsLoader PID appears -> key found in memory
[3/5] Locating payload ...       first block must decrypt to 00 00 00 14 "ftyp"
[4/5] Decrypting ...             progress every 0.5 GiB
[5/5] Done + ffprobe output
```

If it keeps printing *waiting for WsLoader*, the player never started reading the file: click play (or anywhere on the picture) in the player window. The tool also sends Enter/Space every 6 seconds as a nudge.

### How it works (technical)

1. `.wsdcf` = a 728-byte HTTP-like envelope plus AES-128-CBC ciphertext (`padding=RFC2630`).
   Envelope fields: `Encryption-Method`, `Rights-Issuer`, `X-Bitrate`, `Content-Name`, `X-Packaging-Id`.
2. The official player asks `WsLoader.exe` to decrypt; the 16-byte content key lives in that process's heap.
3. This tool reads `WsLoader.exe` memory, treats every 16-byte window as a candidate AES key, and validates it by decrypting the first ciphertext block with `IV = payload[0:16]` and checking the result for the `ftyp` magic (false positives ≈ 2⁻³²).
4. Once confirmed, the payload is decrypted in 8 MB chunks straight to disk.

No patching of the player, no hooking of crypto routines, no dependence on DRM internals.

### Build from source

```bat
pip install cryptography pyinstaller
pyinstaller --onefile --console --name wsdcf_unlock ^
  --hidden-import=_cffi_backend --collect-all=cffi --collect-all=cryptography ^
  wsdcf_unlock.py
```

`build.ps1` does the same thing.

### FAQ

| Symptom | Cause / fix |
|---|---|
| `file not found` | Wrong path, or the file was moved after drag & drop |
| Stuck on *waiting for WsLoader* | Player did not start reading → click play in the player window |
| `key not found` | Same as above; or the file is incomplete and the player cannot open it |
| Output MP4 will not play in Windows Media Player | Source is VP9 → use PotPlayer / VLC / mpv |
| Multi-part release | Decrypt each part, then `ffmpeg -f concat -safe 0 -i list.txt -c copy out.mp4` |

---

## 简体中文

把 DMM / FANZA 的 `.wsdcf`（WebStream DRM 容器）解密成标准可播放的 **MP4**——全程离线，不需要密钥、账号、额度，也不联网。

### 原理

```
 .wsdcf  ──►  官方播放器打开文件
        ──►  内容密钥交给 WsLoader.exe
        ──►  从 WsLoader 内存取出密钥（用 "ftyp" 特征校验）
        ──►  AES-128-CBC 离线解密  ──►  MP4（不转码）
```

* **不要 KEY / 不计次数 / 不用登录**：不与任何服务器通信。
* **无损**：只解密不转码，8K 原档仍是 8K。
* **快**：6 GB 文件约 2~3 分钟（受磁盘速度限制）。
* **不锁文件**：退出时强制结束播放器与 `WsLoader.exe`，源文件不会被占用。

### 运行前提

| 项目 | 说明 |
|---|---|
| Windows 10 / 11 x64 | |
| **已安装 DMM VR Player** | `%LOCALAPPDATA%\DMMVRPlayer\DMMVRPlayer_Windows.exe`。内容密钥只存在于它的 `WsLoader.exe` 里。 |
| Python 3.9+（仅源码打包需要） | `pip install cryptography` |

播放器**不需要真的出画面**。缺解码器（例如 VP9，报错 `0xC00D5212`）不影响使用——只要能打开文件即可。

### 用法

**拖拽**：把 `.wsdcf` 拖到 `wsdcf_unlock.exe` 上。

**命令行**

```bat
wsdcf_unlock.exe "D:\videos\ABC-123.wsdcf"
```

**交互**：双击后粘贴路径回车。

**参数**

| 参数 | 作用 |
|---|---|
| （无） | 完整解密 |
| `--probe` | 只抓密钥并校验 payload 起点，不解密（几秒，用于确认能不能解） |
| `--scan-only` | 仅列出当前运行中的 `WsLoader.exe` PID |

**输出**：同目录同名 `.mp4`，随后打印 `ffprobe` 摘要（编码 / 分辨率 / 帧率 / 时长）。

### 运行时会看到

```
[1/5] 解析容器 ...        信封字段 / 标题 / 候选 payload 起点
[2/5] 拉起播放器 ...      WsLoader PID 出现 → 内存中命中密钥
[3/5] 定位起点 ...        首块必须解出 00 00 00 14 "ftyp"
[4/5] 解密 ...            每 0.5 GiB 打印进度
[5/5] 完成 + ffprobe 结果
```

若一直停在 *等待 WsLoader*，说明播放器没有开始读取文件：在播放器窗口点一下播放或画面区域。程序也会每 6 秒自动发送回车/空格唤一次。

### 技术说明

1. `.wsdcf` = 728 字节的类 HTTP 信封头 + AES-128-CBC 密文（`padding=RFC2630`）。
   信封字段：`Encryption-Method`、`Rights-Issuer`、`X-Bitrate`、`Content-Name`、`X-Packaging-Id`。
2. 官方播放器让 `WsLoader.exe` 负责解密，16 字节内容密钥位于该进程堆内存中。
3. 本工具读取 `WsLoader.exe` 内存，把每个 16 字节窗口当作候选 AES 密钥，用 `IV = payload[0:16]` 解第一个密文块，检查结果是否含 `ftyp` 魔数（误判概率约 2⁻³²）。
4. 确认后按 8 MB 分块直接解密写盘。

不修改播放器、不 hook 加密函数、不依赖 DRM 内部实现。

### 从源码打包

```bat
pip install cryptography pyinstaller
pyinstaller --onefile --console --name wsdcf_unlock ^
  --hidden-import=_cffi_backend --collect-all=cffi --collect-all=cryptography ^
  wsdcf_unlock.py
```

或直接运行 `build.ps1`。

### 常见问题

| 现象 | 原因 / 处理 |
|---|---|
| `文件不存在` | 路径错误，或拖拽后文件被移动 |
| 一直停在 *等待 WsLoader* | 播放器没开始读取 → 在播放器里点一下播放 |
| `没抓到密钥` | 同上；或文件不完整，播放器打不开 |
| 输出 mp4 在 Windows 自带播放器播不了 | 源是 VP9 → 用 PotPlayer / VLC / mpv |
| 多段作品 | 每段分别解密，再用 `ffmpeg -f concat -safe 0 -i list.txt -c copy out.mp4` 拼接 |

---

## License

MIT — see [LICENSE](LICENSE).
