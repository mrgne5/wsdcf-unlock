# wsdcf-unlock

Decrypt DMM / FANZA `.wsdcf` (WebStream DRM) files into a standard, playable **MP4** — offline, without any license key, account, credit, or network.

```
 .wsdcf  ──►  official player (opens the file)
        ──►  content key handed to WsLoader.exe
        ──►  key recovered from WsLoader memory (verified against "ftyp")
        ──►  AES-128-CBC decrypted offline  ──►  MP4 (no re-encode)
```

* **No key / no quota / no login** — it never talks to any server.
* **Lossless** — the file is decrypted, not transcoded (8K stays 8K).
* **Fast** — ~2–3 minutes for a 6 GB file (disk-speed bound).
* **Self-cleaning** — the player and decryptor it spawns are terminated on exit, so your `.wsdcf` is never left locked.

---

## Requirements

| Item | Notes |
|---|---|
| Windows 10 / 11 x64 | |
| **DMM VR Player installed** | `%LOCALAPPDATA%\DMMVRPlayer\DMMVRPlayer_Windows.exe`. The content key only exists inside its `WsLoader.exe`. |
| Python 3.9+ *(source only)* | `pip install cryptography` |

The player does **not** need to actually render video — a missing codec (e.g. VP9) is fine. It only has to open the file.

---

## Usage

### Drag & drop
Drop a `.wsdcf` onto `wsdcf_unlock.exe`.

### Command line
```bat
wsdcf_unlock.exe "D:\videos\ABC-123.wsdcf"
```

### Interactive
Double-click, then paste the path.

### Flags

| Flag | Meaning |
|---|---|
| *(none)* | Full decrypt |
| `--probe` | Recover the key and locate the payload offset only — no decryption (a few seconds) |
| `--scan-only` | Just list running `WsLoader.exe` PIDs |

### Output

`<same folder>\<same name>.mp4`, followed by an `ffprobe` summary (codec / resolution / fps / duration).

---

## What you'll see

```
[1/5] Parsing container ...      envelope fields / title / candidate payload offsets
[2/5] Launching player ...       WsLoader PID appears -> key found in memory
[3/5] Locating payload ...       first block must decrypt to 00 00 00 14 "ftyp"
[4/5] Decrypting ...             progress every 0.5 GiB
[5/5] Done + ffprobe output
```

**If it keeps printing “waiting for WsLoader”** → the player never started reading the file. Click play (or anywhere on the picture) in the player window; the tool also nudges it every 6 seconds with Enter/Space.

---

## How it works (technical)

1. `.wsdcf` = a 728-byte HTTP-like envelope + AES-128-CBC ciphertext (`padding=RFC2630`).
   Envelope fields: `Encryption-Method`, `Rights-Issuer`, `X-Bitrate`, `Content-Name`, `X-Packaging-Id`.
2. The official player asks `WsLoader.exe` to decrypt; the 16-byte content key lives in that process's heap.
3. This tool reads `WsLoader.exe` memory, treats every 16-byte window as a candidate AES key, and validates it by decrypting the first ciphertext block with `IV = payload[0:16]` and checking the result for `ftyp` (4-byte magic — false positives are ~2⁻³²).
4. Once the key is confirmed, the payload is decrypted in 8 MB chunks straight to disk.

No patching, no hooking of crypto functions, no dependence on the DRM internals.

---

## Build from source

```bat
pip install cryptography pyinstaller
pyinstaller --onefile --console --name wsdcf_unlock ^
  --hidden-import=_cffi_backend --collect-all=cffi --collect-all=cryptography ^
  wsdcf_unlock.py
```

`build.ps1` does the same thing.

---

## FAQ

| Symptom | Cause / fix |
|---|---|
| `file not found` | Wrong path, or the file was moved after drag & drop |
| Stuck on “waiting for WsLoader” | Player didn't start reading → click play in the player window |
| `key not found` | Same as above; or the file is incomplete and the player cannot open it |
| Output MP4 won't play in Windows Media Player | Source is VP9 → use PotPlayer / VLC / mpv |
| Multi-part releases | Decrypt each part, then `ffmpeg -f concat -safe 0 -i list.txt -c copy out.mp4` |

---

## 中文说明

把 `.wsdcf` 拖到 `wsdcf_unlock.exe` 上即可，输出同目录同名 `.mp4`。

- **前提**：本机装了官方 DMM VR Player（播放器不需要能出画面，能打开文件就行）
- **不上网**：全程离线，不需要账号、KEY、额度
- **无损**：只解密不转码，8K 原档还是 8K
- **不锁文件**：退出时自动结束播放器与 `WsLoader.exe`
- 参数：`--probe` 只抓密钥不解密；`--scan-only` 列出运行中的 WsLoader

若一直提示“等 WsLoader 出现”，在播放器窗口里点一下播放/画面区域即可。

---

## License

MIT — see [LICENSE](LICENSE).
