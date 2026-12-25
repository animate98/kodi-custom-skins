# COPIED by tools/make_mj_player.py from skin.sixdegrees.custom/scripts/stats.py - edit that one.
# Majan Custom: the live numbers on the Player stats page (DialogPlayerProcessInfo.xml).
#
# Kodi's own bitrates (VideoPlayer.VideoBitrate / AudioBitrate) are the file's header values and never move. This
# runs while the stats page is open (the page starts it; it stops a moment after the page closes, or when another
# copy starts) and once a second writes Window(Home) properties sd.st.* from the box itself:
#   the hardware decoder (/sys/class/vdec/vdec_status): data received -> the live video bitrate, the last minute as
#     a bar graph (sd.st.b0..59, levels 0-12, sd.st.scale), frames decoded / dropped / errors, current frame size
#   the HDMI output (/sys/class/amhdmitx/amhdmitx0): mode, colour format and depth, EOTF, colourimetry, HDCP, ALLM,
#     and what the TV says it can show (HDR formats, peak brightness, Dolby Vision, colour formats)
#   the network (wlan0 / eth0 byte counters, iw link): download rate, signal, link rate, band
#   the system: CPU load and clock, SoC / GPU temperature, Kodi's memory, free memory
# Amlogic sysfs (CoreELEC); anything missing is left empty and the page hides that part.
import re
import subprocess
import time
from urllib.parse import urlparse

import xbmc
import xbmcgui

HOME = xbmcgui.Window(10000)
HDMI = "/sys/class/amhdmitx/amhdmitx0/"
BARS, LEVELS = 60, 12


def read(path):
    try:
        with open(path) as f:
            return f.read()
    except Exception:
        return ""


def prop(key, value):
    HOME.setProperty("sd.st." + key, "" if value is None else str(value))


def mbps(kbps):
    return f"{kbps / 1000:.1f}" if kbps >= 1000 else f"{kbps / 1000:.2f}"


def vdec():
    """the decoder's statistics as {field: value}"""
    out = {}
    for line in read("/sys/class/vdec/vdec_status").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def number(s):
    m = re.search(r"-?\d+(\.\d+)?", s or "")
    return float(m.group(0)) if m else 0.0


def cpu_times():
    f = read("/proc/stat").splitlines()[0].split()[1:]
    v = [int(x) for x in f]
    return sum(v), v[3] + v[4]


def net_bytes():
    best = (0, "")
    for line in read("/proc/net/dev").splitlines()[2:]:
        name, data = line.split(":", 1)
        rx = int(data.split()[0])
        if name.strip() in ("wlan0", "eth0") and rx >= best[0]:
            best = (rx, name.strip())
    return best


def nice_scale(v):
    for s in (5, 10, 20, 30, 40, 60, 80, 100, 150, 200):
        if v <= s * 1000:
            return s
    return 250


def hdmi_static():
    """the HDMI output and the TV's capabilities: these change only with the mode, so every few seconds"""
    cfg = {}
    for line in read(HDMI + "config").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            cfg[k.strip().lower()] = v.strip()
    vic = cfg.get("vic", "")
    mode = vic.split(" ", 1)[1] if " " in vic else read("/sys/class/display/mode").strip()
    m = re.match(r"(\d+)x(\d+)p(\d+)hz", mode) or re.match(r"(\d+)p(\d+)hz", mode)
    if m and len(m.groups()) == 3:
        mode = f"{m.group(1)} × {m.group(2)}  ·  {m.group(3)}p"
    prop("hdmi.mode", mode)
    prop("hdmi.vic", vic.split(" ", 1)[0] if vic else "")
    space = cfg.get("colourspace", "").replace("YUV444", "YCbCr 4:4:4").replace("YUV422", "YCbCr 4:2:2") \
        .replace("YUV420", "YCbCr 4:2:0").replace("RGB444", "RGB")
    prop("hdmi.signal", "  ·  ".join(x for x in (space, cfg.get("colour depth", ""), cfg.get("colourimetry", "")) if x))
    eotf = cfg.get("eotf", "")
    prop("hdmi.eotf", {"HDR10": "HDR10 (PQ, ST 2084)", "HLG": "HLG", "SDR": "SDR (gamma)"}.get(eotf, eotf))
    rng = cfg.get("colour range", "")
    prop("hdmi.range", "" if rng in ("", "default") else rng)
    hdcp = read(HDMI + "hdcp_mode").strip()
    tv_hdcp = read(HDMI + "hdcp_ver").strip()
    prop("hdmi.hdcp", ("off" if hdcp in ("", "off", "0") else "HDCP " + hdcp.replace("14", "1.4").replace("22", "2.2"))
         + (f"  ·  TV supports HDCP {tv_hdcp.replace('14', '1.4').replace('22', '2.2')}" if tv_hdcp else ""))
    allm = read(HDMI + "allm_mode").strip()
    prop("hdmi.allm", "on" if allm not in ("", "0") else "off")
    # the TV (EDID)
    cap = read(HDMI + "hdr_cap")
    fmts = []
    if re.search(r"SMPTE ST 2084:\s*1", cap):
        fmts.append("HDR10")
    if re.search(r"HDR10Plus Supported:\s*1", cap):
        fmts.append("HDR10+")
    if re.search(r"Hybrid Log-Gamma:\s*1", cap):
        fmts.append("HLG")
    dv = read(HDMI + "dv_cap")
    has_dv = bool(dv.strip()) and not re.search(r"(don't|not) support", dv, re.I)
    if has_dv:
        fmts.append("Dolby Vision")
    missing = [f for f in ("HDR10", "HDR10+", "HLG", "Dolby Vision") if f not in fmts]
    prop("tv.hdr", "  ·  ".join(fmts) + (f"   (no {', '.join(missing)})" if missing else ""))
    prop("tv.dv", "1" if has_dv else "")
    m = re.search(r"Max:\s*(\d+)", cap)
    if m and int(m.group(1)):
        prop("tv.nits", f"{50 * 2 ** (int(m.group(1)) / 32):.0f}")   # CTA-861.3 desired content max luminance
    dc = [l.strip() for l in read(HDMI + "dc_cap").splitlines() if l.strip()]
    best = max(dc, key=lambda s: (int(number(s.split(",")[-1])), s.startswith("444")), default="")
    prop("tv.color", best.replace("444", "4:4:4").replace("422", "4:2:2").replace("420", "4:2:0")
         .replace("rgb", "RGB").replace(",", " ").replace("bit", "-bit") if best else "")
    modes = [l.strip().rstrip("*") for l in read(HDMI + "disp_cap").splitlines() if l.strip().startswith("2160")]
    prop("tv.modes", "  ·  ".join(m.replace("2160p", "").replace("hz", "") for m in modes) + (" Hz at 2160p" if modes else ""))


def wifi():
    try:
        out = subprocess.run(["iw", "dev", "wlan0", "link"], capture_output=True, text=True, timeout=2).stdout
    except Exception:
        out = ""
    sig = re.search(r"signal:\s*(-?\d+)", out)
    rx = re.search(r"rx bitrate:\s*([\d.]+) MBit/s\s*(\d+MHz)?\s*(\S+)?", out)
    freq = re.search(r"freq:\s*([\d.]+)", out)
    if not sig:
        prop("wifi", "")
        return
    dbm = int(sig.group(1))
    quality = "excellent" if dbm >= -50 else "good" if dbm >= -60 else "fair" if dbm >= -70 else "weak"
    band = ""
    if freq:
        f = float(freq.group(1))
        band = "6 GHz" if f > 5900 else "5 GHz" if f > 4900 else "2.4 GHz"
    std = ""
    if rx and rx.group(3):
        std = {"HE": "Wi-Fi 6", "VHT": "Wi-Fi 5", "MCS": "Wi-Fi 4"}.get(re.sub(r"-.*", "", rx.group(3)), "")
    parts = [f"{dbm} dBm {quality}", band, " ".join(x for x in (std, f"{float(rx.group(1)):.0f} Mb/s" if rx else "") if x)]
    prop("wifi", "  ·  ".join(p for p in parts if p.strip()))


def host():
    url = xbmc.getInfoLabel("Player.Filenameandpath")
    h = urlparse(url).hostname or ""
    names = {"tb-cdn.io": "TorBox", "tb-cdn.earth": "TorBox", "torbox.app": "TorBox", "real-debrid.com": "Real-Debrid", "rdeb.io": "Real-Debrid",
             "alldebrid.com": "AllDebrid", "debrid.it": "AllDebrid", "premiumize.me": "Premiumize",
             "offcloud.com": "Offcloud", "easydebrid.com": "EasyDebrid"}
    who = next((v for k, v in names.items() if h.endswith(k)), "")
    prop("host", (f"{who}  ·  {h}" if who else h) if h else ("local file" if url else ""))


def release():
    """the release name (POV's pick, else the file): its source type, and a Dolby Vision layer the TV doesn't show"""
    name = HOME.getProperty("pp.nowfile") if HOME.getProperty("pp.nowfor") == xbmc.getInfoLabel("VideoPlayer.Title") else ""
    name = name or xbmc.getInfoLabel("Player.Filename")
    up = re.sub(r"[._]", " ", name).upper()
    kind = next((k for p, k in ((r"\bREMUX\b", "Remux"), (r"\bBLU ?RAY\b|\bBDRIP\b|\bBRRIP\b", "Blu-ray encode"),
                                 (r"\bWEB ?DL\b", "WEB-DL"), (r"\bWEB ?RIP\b", "WEBRip"), (r"\bHDTV\b", "HDTV"))
                 if re.search(p, up)), "")
    prop("release", kind)
    hdr = xbmc.getInfoLabel("VideoPlayer.HdrType")
    if re.search(r"\b(DV|DOVI|DOLBY ?VISION)\b", up) and hdr != "dolbyvision":
        tv = "the TV doesn't support it" if not HOME.getProperty("sd.st.tv.dv") else "not used"
        prop("dvnote", f"Dolby Vision in the file ({tv}): playing its {'HDR10' if hdr == 'hdr10' else hdr.upper() or 'base'} layer")
    else:
        prop("dvnote", "")


def main():
    token = str(time.time())
    HOME.setProperty("sd.st.token", token)
    mon = xbmc.Monitor()
    hist = []
    last = None          # (time, decoder total KB, net bytes, cpu total, cpu idle)
    peak = total_kb = 0.0
    net0 = None
    tick = 0
    closed_since = None
    prop("live", "1")
    while not mon.abortRequested():
        if HOME.getProperty("sd.st.token") != token:
            return                      # a newer copy took over
        if not xbmc.getCondVisibility("Window.IsVisible(playerprocessinfo)"):
            closed_since = closed_since or time.time()
            if time.time() - closed_since > 2:
                break
        else:
            closed_since = None
        now = time.time()
        v = vdec()
        kb = number(v.get("total data"))
        rx, iface = net_bytes()
        ct, ci = cpu_times()
        if last and now > last[0]:
            dt = now - last[0]
            # video: the decoder's input over the last second (KB = 1024 bytes)
            dkb = kb - last[1]
            live = max(dkb, 0) * 8 * 1.024 / dt          # kb/s
            if not kb:      # a decoder that doesn't count its data (H.264 on this box): the rate it reports itself
                live, dkb = number(v.get("bit rate")), 0
            paused = xbmc.getCondVisibility("Player.Paused")
            if not paused and dkb >= 0:
                hist.append(live)
                hist = hist[-BARS:]
                peak = max(peak, live)
                total_kb += dkb
            prop("vbr", "paused" if paused else mbps(live))
            prop("vbr.unit", "" if paused else "Mb/s")
            if hist:
                avg = sum(hist) / len(hist)
                prop("vbr.stats", f"1-min avg {mbps(avg)}  ·  peak {mbps(peak)}  ·  low {mbps(min(hist))} Mb/s")
                scale = nice_scale(max(hist))
                prop("scale", f"{scale} Mb/s")
                pad = [None] * (BARS - len(hist)) + hist
                for i, x in enumerate(pad):
                    prop(f"b{i}", "" if x is None else max(1, round(x / (scale * 1000) * LEVELS)))
            # network
            drx = rx - last[2]
            prop("net", f"{drx * 8 / dt / 1e6:.1f} Mb/s" + (f"  on {iface}" if iface else ""))
            if net0 is not None:
                prop("net.total", f"{(rx - net0) / 1e6:,.0f} MB since this page opened")
            # cpu
            dct, dci = ct - last[3], ci - last[4]
            if dct > 0:
                prop("cpu", f"{100 * (dct - dci) / dct:.0f}%")
        net0 = rx if net0 is None else net0
        last = (now, kb, rx, ct, ci)
        # decoder
        prop("dec.name", v.get("device name", "").replace("amvdec_", ""))
        prop("dec.frames", f"{int(number(v.get('frame count'))):,}")
        prop("dec.drops", f"{int(number(v.get('drop count'))):,}")
        prop("dec.errors", f"{int(number(v.get('fra err count')) + number(v.get('hw err count'))):,}")
        prop("dec.bad", "1" if number(v.get("drop count")) + number(v.get("fra err count")) + number(v.get("hw err count")) else "")
        prop("dec.frame", f"{int(number(v.get('frame data')))} KB" if kb else "")
        prop("dec.rate", f"{int(number(v.get('bit rate'))) / 1000:.1f} Mb/s" if v.get("bit rate") else "")
        prop("dec.received", f"{kb / 1024:,.0f} MB" if kb else "")
        w, h = int(number(v.get("frame width"))), int(number(v.get("frame height")))
        if w and h:
            prop("size", f"{w} × {h}")
            sw, sh = number(xbmc.getInfoLabel("System.ScreenWidth")), number(xbmc.getInfoLabel("System.ScreenHeight"))
            if sw and sh:
                k = min(sw / w, sh / h)
                bars = "letterboxed" if sw / w < sh / h - 0.01 else "pillarboxed" if sh / h < sw / w - 0.01 else "full frame"
                prop("fit", f"{k:.2f}x  ·  {bars}" if abs(k - 1) > 0.005 else f"1:1  ·  {bars}")
        # source frame vs display: refresh matching
        fps_s = xbmc.getInfoLabel("Player.Process(videofps)")
        res = xbmc.getInfoLabel("System.ScreenResolution")
        hz_s = re.search(r"@\s*([\d.]+)", res)
        fps, hz = number(fps_s), number(hz_s.group(1)) if hz_s else 0
        if fps and hz:
            ratio = hz / fps
            ok = abs(ratio - round(ratio)) < 0.002
            prop("match", f"{hz_s.group(1)} Hz for {fps_s} fps  ·  " + ("matched" + (f" ({round(ratio)}x)" if round(ratio) > 1 else "") if ok else "not matched: expect judder"))
            prop("match.bad", "" if ok else "1")
        # system
        prop("mhz", f"{int(number(read('/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq'))) // 1000} MHz")
        prop("temp", f"SoC {number(read('/sys/class/thermal/thermal_zone0/temp')) / 1000:.0f} °C  ·  GPU {number(read('/sys/class/thermal/thermal_zone2/temp')) / 1000:.0f} °C")
        rss = re.search(r"VmRSS:\s*(\d+)", read("/proc/self/status"))
        avail = re.search(r"MemAvailable:\s*(\d+)", read("/proc/meminfo"))
        total = re.search(r"MemTotal:\s*(\d+)", read("/proc/meminfo"))
        if rss and avail and total:
            prop("mem", f"Kodi {int(rss.group(1)) // 1024} MB  ·  {int(avail.group(1)) // 1024} of {int(total.group(1)) // 1024} MB free")
        if tick % 5 == 0:
            hdmi_static()
            wifi()
            host()
            release()
        tick += 1
        mon.waitForAbort(1)
    HOME.clearProperty("sd.st.live")


main()
