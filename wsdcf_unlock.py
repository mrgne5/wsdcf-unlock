#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
wsdcf_unlock.py  ——  一键解 DMM/FANZA 的 .wsdcf（WebStream DRM）

原理（全自动，不需要任何 KEY / 账号 / 额度）：
  1. 用官方 DMM VR Player 打开 .wsdcf（它内部会把内容密钥交给 WsLoader.exe）
  2. 从 WsLoader.exe 内存里把 AES-128 内容密钥捞出来（用已知明文 "ftyp" 特征校验）
  3. 用 AES-128-CBC 离线解密整只文件 -> 标准 mp4

用法：
  python wsdcf_unlock.py "C:\\path\\file.wsdcf"          # 解密
  python wsdcf_unlock.py "C:\\path\\file.wsdcf" --probe   # 只找密钥，不解密
  python wsdcf_unlock.py --scan-only                      # 扫当前已在播放的 WsLoader

依赖：pip install cryptography
"""
import ctypes, ctypes.wintypes as wt
import os, re, subprocess, sys, time

# 让控制台按 UTF-8 显示中文
try:
    ctypes.windll.kernel32.SetConsoleOutputCP(65001)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

PLAYER = os.path.expandvars(r"%LOCALAPPDATA%\DMMVRPlayer\DMMVRPlayer_Windows.exe")

# ---------------- Win32 ----------------
k32 = ctypes.WinDLL("kernel32", use_last_error=True)

class MBI(ctypes.Structure):
    _fields_ = [("BaseAddress", ctypes.c_ulonglong), ("AllocationBase", ctypes.c_ulonglong),
                ("AllocationProtect", wt.DWORD), ("Alignment1", wt.DWORD),
                ("RegionSize", ctypes.c_ulonglong), ("State", wt.DWORD),
                ("Protect", wt.DWORD), ("Type", wt.DWORD), ("Alignment2", wt.DWORD)]

k32.VirtualQueryEx.argtypes = [wt.HANDLE, ctypes.c_ulonglong, ctypes.POINTER(MBI), ctypes.c_size_t]
k32.VirtualQueryEx.restype = ctypes.c_size_t
k32.OpenProcess.restype = wt.HANDLE
k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]

def find_pids(name):
    import subprocess as sp
    out = sp.run(["tasklist", "/FI", f"IMAGENAME eq {name}", "/FO", "CSV", "/NH"],
                 capture_output=True, text=True, errors="ignore").stdout
    pids = []
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) >= 2 and parts[0].lower() == name.lower():
            try:
                pids.append(int(parts[1]))
            except ValueError:
                pass
    return pids

def read_regions(pid, max_region=64 << 20):
    h = k32.OpenProcess(0x0410, False, pid)
    if not h:
        return None, []
    mbi = MBI(); addr = 0; regions = []
    while k32.VirtualQueryEx(h, addr, ctypes.byref(mbi), ctypes.sizeof(mbi)) == ctypes.sizeof(mbi):
        if mbi.State == 0x1000 and mbi.Type in (0x20000, 0x40000) and mbi.Protect in (0x04, 0x08, 0x40, 0x80):
            if 0x1000 <= mbi.RegionSize <= max_region:
                regions.append((mbi.BaseAddress, mbi.RegionSize))
        nxt = mbi.BaseAddress + mbi.RegionSize
        if nxt <= addr:
            break
        addr = nxt
    return h, regions

def dump_mem(h, regions):
    buf = ctypes.create_string_buffer(1 << 20)
    nread = ctypes.c_size_t()
    out = []
    for base, size in regions:
        data = bytearray()
        off = 0
        while off < size:
            chunk = min(1 << 20, size - off)
            if k32.ReadProcessMemory(h, ctypes.c_void_p(base + off), buf, chunk, ctypes.byref(nread)) and nread.value:
                data += buf.raw[:nread.value]
            off += chunk
        out.append((base, bytes(data)))
    return out

# ---------------- wsdcf 解析 ----------------
def envelope_end(path):
    """返回 (payload_offset, info)"""
    with open(path, "rb") as f:
        head = f.read(8192)
    info = {}
    for m in re.finditer(rb"([A-Za-z][A-Za-z0-9-]{2,40}):[ \t]?([^\r\n\x00-\x08\x0b-\x1f\x7f]*)", head):
        try:
            info[m.group(1).decode("latin1")] = m.group(2).decode("utf-8", "replace").strip()
        except Exception:
            pass
    last = 0
    for m in re.finditer(rb"[A-Za-z][A-Za-z0-9-]{2,40}:[^\r\n]*\r\n", head):
        last = m.end()
    return last, info

def try_offsets(path):
    """给出若干候选 payload 起点"""
    end, info = envelope_end(path)
    cands = []
    for base in (end, end - 8, end + 8):
        for d in range(-16, 17, 8):
            o = base + d
            if o > 0 and o not in cands:
                cands.append(o)
    return cands, info

# ---------------- 密钥搜索 ----------------
def looks_mp4(b):
    return len(b) >= 8 and b[4:8] == b"ftyp"

def hunt_key(pid, pairs, stride=16):
    """pairs: [(iv16, c16)]；返回 (key_hex, plain_hex)"""
    h, regions = read_regions(pid)
    if not h:
        return None, None, 0
    maps = dump_mem(h, regions)
    total = 0
    for base, data in maps:
        total += len(data)
        n = len(data)
        for i in range(0, n - 16, stride):
            key = data[i:i + 16]
            for iv, c0 in pairs:
                try:
                    d = Cipher(algorithms.AES(key), modes.ECB()).decryptor()
                    p = d.update(c0)
                except Exception:
                    continue
                plain = bytes(a ^ b for a, b in zip(p, iv))
                if looks_mp4(plain):
                    return key.hex(), plain.hex(), total
    return None, None, total

# ---------------- 解密 ----------------
def decrypt(path, out, key_hex, offset):
    key = bytes.fromhex(key_hex)
    with open(path, "rb") as f:
        f.seek(offset)
        iv = f.read(16)
        total = os.path.getsize(path) - (offset + 16)
        total -= total % 16
        made = 0
        with open(out, "wb") as o:
            dec = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
            CH = 8 << 20
            while made < total:
                chunk = f.read(min(CH, total - made))
                if not chunk:
                    break
                o.write(dec.update(chunk))
                made += len(chunk)
                if made % (512 << 20) < CH:
                    print(f"    {made / 1024**3:.2f} GiB", flush=True)
            o.write(dec.finalize())
    return total

# ---------------- 主流程 ----------------
def find_ffprobe():
    """按优先级找 ffprobe：打包目录 -> exe 同目录 -> PATH"""
    cands = []
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        cands.append(os.path.join(base, "ffprobe.exe"))
        cands.append(os.path.join(os.path.dirname(sys.executable), "ffprobe.exe"))
    here = os.path.dirname(os.path.abspath(__file__))
    cands.append(os.path.join(here, "ffprobe.exe"))
    for c in cands:
        if os.path.exists(c):
            return c
    from shutil import which
    return which("ffprobe")

def kill_players():
    """收尾：确保播放器 / 解密器都退出，释放对 .wsdcf 的占用"""
    for img in ("WsLoader.exe", "DMMVRPlayer_Windows.exe"):
        try:
            subprocess.run(["taskkill", "/F", "/IM", img],
                           capture_output=True, creationflags=0x08000000)
        except Exception:
            pass

def nudge_player():
    """给播放器窗口发个回车/空格，促使它真正开始播放"""
    try:
        u32 = ctypes.windll.user32
        hwnd = u32.FindWindowW(None, "DMMVRPlayer_Windows")
        if not hwnd:
            return False
        u32.ShowWindow(hwnd, 9)
        u32.SetForegroundWindow(hwnd)
        for vk in (0x0D, 0x20):
            u32.keybd_event(vk, 0, 0, 0)
            time.sleep(0.05)
            u32.keybd_event(vk, 0, 2, 0)
            time.sleep(0.2)
        return True
    except Exception:
        return False

def main():
    args = [a for a in sys.argv[1:]]
    if not args:
        print("=" * 60)
        print(" wsdcf 一键解密  (DMM / FANZA WebStream)")
        print("=" * 60)
        try:
            p = input("把 .wsdcf 路径粘贴到这里后回车: ").strip().strip('"')
        except Exception:
            p = ""
        if not p:
            print(__doc__)
            return
        args = [p]
    probe_only = "--probe" in args
    scan_only = "--scan-only" in args
    args = [a for a in args if not a.startswith("--")]

    if scan_only:
        pids = find_pids("WsLoader.exe")
        if not pids:
            print("[!] 没有正在运行的 WsLoader.exe（先让播放器播一下 wsdcf）")
            return
        print("[*] 只扫描模式，WsLoader PID:", pids)
        return

    path = args[0]
    if not os.path.exists(path):
        print("[!] 文件不存在:", path); return

    print("=" * 60)
    print(" wsdcf 一键解密")
    print("=" * 60)
    print("[1/5] 解析容器 ...")
    cands, info = try_offsets(path)
    print("      信封字段:", ", ".join(list(info)[:6]) or "(未识别)")
    if "Content-Name" in info:
        print("      标题:", info["Content-Name"][:60])
    print("      候选 payload 起点:", [hex(c) for c in cands[:4]])

    key_hex = None
    if not key_hex:
        print("[2/5] 拉起官方播放器，让它把内容密钥交给 WsLoader ...")
        if not os.path.exists(PLAYER):
            print("[!] 找不到 DMM VR Player:", PLAYER); return
        proc = subprocess.Popen([PLAYER, path])
        deadline = time.time() + 180
        found = None
        idle = 0
        print("      提示：如果画面没出来，请在播放器窗口里点一下播放/画面区域", flush=True)
        while time.time() < deadline and not found:
            time.sleep(3)
            pids = find_pids("WsLoader.exe")
            if not pids:
                idle += 1
                if idle % 2 == 0:
                    nudge_player()
                print("      ... 等 WsLoader 出现", flush=True)
                continue
            print("      WsLoader PID:", pids, flush=True)
            # 用文件头构造已知明文对
            with open(path, "rb") as f:
                head = f.read(max(cands) + 64)
            pairs = []
            for o in cands:
                pairs.append((head[o:o + 16], head[o + 16:o + 32]))   # IV=payload[0:16]
                pairs.append((b"\0" * 16, head[o:o + 16]))            # IV=0
            for pid in pids:
                k, plain, scanned = hunt_key(pid, pairs)
                if k:
                    print(f"      扫了 {scanned/1048576:.1f} MB 内存，命中密钥")
                    found = (k, plain, o if False else None)
                    key_hex = k
                    break
            if not found:
                print("      ... 还没命中，继续等（解密上下文可能要几秒）", flush=True)
        kill_players()
        time.sleep(1)
        if not key_hex:
            print("[!] 没抓到密钥：确认播放器里这只文件是能正常播放的（解码器缺失也不影响抓密钥）")
            return

    print("[3/5] 定位 payload 起点 ...")
    # 用密钥反推正确起点
    key = bytes.fromhex(key_hex)
    with open(path, "rb") as f:
        head = f.read(max(cands) + 64)
    good = None
    for o in cands:
        for iv, c0 in ((head[o:o+16], head[o+16:o+32]), (b"\0"*16, head[o:o+16])):
            d = Cipher(algorithms.AES(key), modes.ECB()).decryptor()
            p = bytes(a ^ b for a, b in zip(d.update(c0), iv))
            if looks_mp4(p):
                good = o
                hdr = p
                break
        if good:
            break
    if good is None:
        print("[!] 密钥对不上文件（可能密钥来自别的文件）"); return
    print(f"      起点 = {good:#x}，解密后首块 = {hdr.hex()}")

    if probe_only:
        print("[*] --probe 模式，到此为止")
        return

    print("[4/5] 开始解密 ...")
    out = os.path.splitext(path)[0] + ".mp4"
    n = decrypt(path, out, key_hex, good)
    print(f"[5/5] 完成：{out}  ({n/1024**3:.2f} GiB)")

    # 验证
    ff = find_ffprobe()
    if ff:
        try:
            r = subprocess.run([ff, "-v", "error", "-show_entries",
                                "stream=codec_name,width,height,avg_frame_rate",
                                "-show_entries", "format=duration",
                                "-of", "default=noprint_wrappers=1", out],
                               capture_output=True, text=True, timeout=120)
            print("---- ffprobe ----")
            print(r.stdout.strip())
        except Exception:
            pass

if __name__ == "__main__":
    try:
        main()
    finally:
        kill_players()   # 退出前一定把播放器/解密器收掉，释放 .wsdcf 占用
