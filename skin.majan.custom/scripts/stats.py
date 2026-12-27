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
from __future__ import annotations

import re
import subprocess
import time
from typing import NamedTuple
from urllib.parse import urlparse

import xbmc
import xbmcgui

HOME = xbmcgui.Window(10000)
HDMI = "/sys/class/amhdmitx/amhdmitx0/"
CPU_CLOCK = "/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq"
SOC, GPU = "/sys/class/thermal/thermal_zone0/temp", "/sys/class/thermal/thermal_zone2/temp"
BARS, LEVELS = 60, 12
SCALES = (5, 10, 20, 30, 40, 60, 80, 100, 150, 200)     # the bar graph's height, Mb/s
SLOW = 5                    # what hardly changes (the TV, the Wi-Fi, the file) is read every so many seconds
HOSTS = {"tb-cdn.io": "TorBox", "tb-cdn.earth": "TorBox", "torbox.app": "TorBox", "real-debrid.com": "Real-Debrid",
         "rdeb.io": "Real-Debrid", "alldebrid.com": "AllDebrid", "debrid.it": "AllDebrid", "premiumize.me": "Premiumize",
         "offcloud.com": "Offcloud", "easydebrid.com": "EasyDebrid"}
# in a release's name (dots as spaces, capitals): the source it was made from
SOURCES = ((r"\bREMUX\b", "Remux"), (r"\bBLU ?RAY\b|\bBDRIP\b|\bBRRIP\b", "Blu-ray encode"), (r"\bWEB ?DL\b", "WEB-DL"),
           (r"\bWEB ?RIP\b", "WEBRip"), (r"\bHDTV\b", "HDTV"))


def read(path: str) -> str:
    """"" when this box hasn't got it: the page hides that part (not logged: it is asked for every second)"""
    try:
        with open(path) as f:
            return f.read()
    except (OSError, UnicodeDecodeError):
        return ""


def prop(key: str, value: object) -> None:
    HOME.setProperty("sd.st." + key, "" if value is None else str(value))


def joined(*parts: str) -> str:
    return "  ·  ".join(part for part in parts if part)


def mbps(kbps: float) -> str:
    return f"{kbps / 1000:.1f}" if kbps >= 1000 else f"{kbps / 1000:.2f}"


def fields(path: str) -> dict[str, str]:
    """a file of "name: value" lines as a dict"""
    pairs = (line.split(":", 1) for line in read(path).splitlines() if ":" in line)
    return {name.strip(): value.strip() for name, value in pairs}


def number(text: str | None) -> float:
    m = re.search(r"-?\d+(\.\d+)?", text or "")
    return float(m.group(0)) if m else 0.0


def whole(text: str | None) -> int:
    return int(number(text))


def cpu_times() -> tuple[int, int]:
    """(all of it, idle)"""
    times = [int(x) for x in read("/proc/stat").splitlines()[0].split()[1:]]
    return sum(times), times[3] + times[4]


def net_bytes() -> tuple[int, str]:
    """(received, by which of them): the busier of Wi-Fi and cable"""
    best = (0, "")
    for line in read("/proc/net/dev").splitlines()[2:]:
        name, data = line.split(":", 1)
        received = int(data.split()[0])
        if name.strip() in ("wlan0", "eth0") and received >= best[0]:
            best = (received, name.strip())
    return best


def nice_scale(kbps: float) -> int:
    return next((scale for scale in SCALES if kbps <= scale * 1000), 250)


# ---- the HDMI output and the TV: these change only with the mode ----------------------------------------------------
def hdcp_name(text: str | None) -> str:
    return text.replace("14", "1.4").replace("22", "2.2")


def show_output() -> None:
    config = {name.lower(): value for name, value in fields(HDMI + "config").items()}
    vic = config.get("vic", "")
    mode = vic.split(" ", 1)[1] if " " in vic else read("/sys/class/display/mode").strip()
    m = re.match(r"(\d+)x(\d+)p(\d+)hz", mode)
    if m:
        mode = f"{m.group(1)} × {m.group(2)}  ·  {m.group(3)}p"
    prop("hdmi.mode", mode)
    prop("hdmi.vic", vic.split(" ", 1)[0] if vic else "")
    space = config.get("colourspace", "").replace("YUV444", "YCbCr 4:4:4").replace("YUV422", "YCbCr 4:2:2") \
        .replace("YUV420", "YCbCr 4:2:0").replace("RGB444", "RGB")
    prop("hdmi.signal", joined(space, config.get("colour depth", ""), config.get("colourimetry", "")))
    eotf = config.get("eotf", "")
    prop("hdmi.eotf", {"HDR10": "HDR10 (PQ, ST 2084)", "HLG": "HLG", "SDR": "SDR (gamma)"}.get(eotf, eotf))
    colour_range = config.get("colour range", "")
    prop("hdmi.range", "" if colour_range == "default" else colour_range)
    hdcp, tv_hdcp = read(HDMI + "hdcp_mode").strip(), read(HDMI + "hdcp_ver").strip()
    prop("hdmi.hdcp", ("off" if hdcp in ("", "off", "0") else "HDCP " + hdcp_name(hdcp))
         + (f"  ·  TV supports HDCP {hdcp_name(tv_hdcp)}" if tv_hdcp else ""))
    allm = read(HDMI + "allm_mode").strip()
    prop("hdmi.allm", "on" if allm not in ("", "0") else "off")


def show_tv() -> None:
    """what the TV says it can show (EDID)"""
    hdr, dolby_vision = read(HDMI + "hdr_cap"), read(HDMI + "dv_cap")
    has_dv = bool(dolby_vision.strip()) and not re.search(r"(don't|not) support", dolby_vision, re.I)
    formats = {"HDR10": re.search(r"SMPTE ST 2084:\s*1", hdr), "HDR10+": re.search(r"HDR10Plus Supported:\s*1", hdr),
               "HLG": re.search(r"Hybrid Log-Gamma:\s*1", hdr), "Dolby Vision": has_dv}
    missing = ", ".join(name for name, there in formats.items() if not there)
    prop("tv.hdr", joined(*(name for name, there in formats.items() if there)) + (f"   (no {missing})" if missing else ""))
    prop("tv.dv", "1" if has_dv else "")
    m = re.search(r"Max:\s*(\d+)", hdr)
    if m and int(m.group(1)):
        prop("tv.nits", f"{50 * 2 ** (int(m.group(1)) / 32):.0f}")   # CTA-861.3 desired content max luminance
    colours = [line.strip() for line in read(HDMI + "dc_cap").splitlines() if line.strip()]
    best = max(colours, key=lambda s: (whole(s.split(",")[-1]), s.startswith("444")), default="")
    prop("tv.color", best.replace("444", "4:4:4").replace("422", "4:2:2").replace("420", "4:2:0")
         .replace("rgb", "RGB").replace(",", " ").replace("bit", "-bit"))
    modes = [line.strip().rstrip("*") for line in read(HDMI + "disp_cap").splitlines() if line.strip().startswith("2160")]
    prop("tv.modes", "  ·  ".join(mode.replace("2160p", "").replace("hz", "") for mode in modes)
         + (" Hz at 2160p" if modes else ""))


# ---- the Wi-Fi, and the file ----------------------------------------------------------------------------------------
def show_wifi() -> None:
    try:
        link = subprocess.run(["iw", "dev", "wlan0", "link"], capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.SubprocessError):       # (no iw here, or no answer: as without Wi-Fi)
        link = ""
    signal = re.search(r"signal:\s*(-?\d+)", link)
    if not signal:
        prop("wifi", "")
        return
    dbm = int(signal.group(1))
    quality = "excellent" if dbm >= -50 else "good" if dbm >= -60 else "fair" if dbm >= -70 else "weak"
    band = ""
    frequency = re.search(r"freq:\s*([\d.]+)", link)
    if frequency:
        mhz = float(frequency.group(1))
        band = "6 GHz" if mhz > 5900 else "5 GHz" if mhz > 4900 else "2.4 GHz"
    standard = speed = ""
    rate = re.search(r"rx bitrate:\s*([\d.]+) MBit/s\s*(\d+MHz)?\s*(\S+)?", link)
    if rate:
        speed = f"{float(rate.group(1)):.0f} Mb/s"
        coding = re.sub(r"-.*", "", rate.group(3) or "")
        standard = {"HE": "Wi-Fi 6", "VHT": "Wi-Fi 5", "MCS": "Wi-Fi 4"}.get(coding, "")
    prop("wifi", joined(f"{dbm} dBm {quality}", band, " ".join(x for x in (standard, speed) if x)))


def show_host() -> None:
    url = xbmc.getInfoLabel("Player.Filenameandpath")
    host = urlparse(url).hostname or ""
    service = next((name for end, name in HOSTS.items() if host.endswith(end)), "")
    prop("host", joined(service, host) or ("local file" if url else ""))


def show_release() -> None:
    """the release name (POV's pick, else the file): its source type, and a Dolby Vision layer the TV doesn't show"""
    picked = HOME.getProperty("pp.nowfor") == xbmc.getInfoLabel("VideoPlayer.Title")
    name = (HOME.getProperty("pp.nowfile") if picked else "") or xbmc.getInfoLabel("Player.Filename")
    name = re.sub(r"[._]", " ", name).upper()
    prop("release", next((source for pattern, source in SOURCES if re.search(pattern, name)), ""))
    hdr = xbmc.getInfoLabel("VideoPlayer.HdrType")
    if hdr == "dolbyvision" or not re.search(r"\b(DV|DOVI|DOLBY ?VISION)\b", name):
        prop("dvnote", "")
        return
    why = "not used" if HOME.getProperty("sd.st.tv.dv") else "the TV doesn't support it"
    prop("dvnote", f"Dolby Vision in the file ({why}): playing its {'HDR10' if hdr == 'hdr10' else hdr.upper() or 'base'} layer")


# ---- once a second --------------------------------------------------------------------------------------------------
class Sample(NamedTuple):
    """the counters at one moment"""
    at: float
    video_kb: float         # KB = 1024 bytes
    received: int           # bytes
    cpu_all: int
    cpu_idle: int


class Live:
    """what is worked out from one second to the next"""
    def __init__(self) -> None:
        self.last = None                # the Sample before
        self.first_received = None
        self.rates = []                 # kb/s, the last minute
        self.peak = 0.0

    def show(self, decoder: dict[str, str]) -> None:
        received, interface = net_bytes()
        now = Sample(time.time(), number(decoder.get("total data")), received, *cpu_times())
        if self.last and now.at > self.last.at:
            seconds = now.at - self.last.at
            self.show_video(decoder, now, seconds)
            rate = (received - self.last.received) * 8 / seconds / 1e6
            prop("net", f"{rate:.1f} Mb/s" + (f"  on {interface}" if interface else ""))
            prop("net.total", f"{(received - self.first_received) / 1e6:,.0f} MB since this page opened")
            cpu, idle = now.cpu_all - self.last.cpu_all, now.cpu_idle - self.last.cpu_idle
            if cpu > 0:
                prop("cpu", f"{100 * (cpu - idle) / cpu:.0f}%")
        if self.first_received is None:
            self.first_received = received
        self.last = now

    def show_video(self, decoder: dict[str, str], now: Sample, seconds: float) -> None:
        """the live bitrate: the decoder's input over the last second"""
        grown = now.video_kb - self.last.video_kb
        rate = max(grown, 0) * 8 * 1.024 / seconds          # kb/s
        if not now.video_kb:    # a decoder that doesn't count its data (H.264 on this box): the rate it reports itself
            rate, grown = number(decoder.get("bit rate")), 0
        paused = xbmc.getCondVisibility("Player.Paused")
        if not paused and grown >= 0:
            self.rates = [*self.rates, rate][-BARS:]
            self.peak = max(self.peak, rate)
        prop("vbr", "paused" if paused else mbps(rate))
        prop("vbr.unit", "" if paused else "Mb/s")
        if self.rates:
            self.show_graph()

    def show_graph(self) -> None:
        average = sum(self.rates) / len(self.rates)
        prop("vbr.stats", f"1-min avg {mbps(average)}  ·  peak {mbps(self.peak)}  ·  low {mbps(min(self.rates))} Mb/s")
        scale = nice_scale(max(self.rates))
        prop("scale", f"{scale} Mb/s")
        for n, rate in enumerate([None] * (BARS - len(self.rates)) + self.rates):
            prop(f"b{n}", "" if rate is None else max(1, round(rate / (scale * 1000) * LEVELS)))


def show_decoder(decoder: dict[str, str]) -> None:
    dropped = number(decoder.get("drop count"))
    errors = number(decoder.get("fra err count")) + number(decoder.get("hw err count"))
    kb = number(decoder.get("total data"))
    prop("dec.name", decoder.get("device name", "").replace("amvdec_", ""))
    prop("dec.frames", f"{whole(decoder.get('frame count')):,}")
    prop("dec.drops", f"{int(dropped):,}")
    prop("dec.errors", f"{int(errors):,}")
    prop("dec.bad", "1" if dropped + errors else "")
    prop("dec.frame", f"{whole(decoder.get('frame data'))} KB" if kb else "")
    prop("dec.rate", f"{whole(decoder.get('bit rate')) / 1000:.1f} Mb/s" if decoder.get("bit rate") else "")
    prop("dec.received", f"{kb / 1024:,.0f} MB" if kb else "")


def show_size(decoder: dict[str, str]) -> None:
    """the picture's size, and how it sits on the screen"""
    width, height = whole(decoder.get("frame width")), whole(decoder.get("frame height"))
    if not width or not height:
        return
    prop("size", f"{width} × {height}")
    screen_w, screen_h = number(xbmc.getInfoLabel("System.ScreenWidth")), number(xbmc.getInfoLabel("System.ScreenHeight"))
    if not screen_w or not screen_h:
        return
    across, down = screen_w / width, screen_h / height
    bars = "letterboxed" if across < down - 0.01 else "pillarboxed" if down < across - 0.01 else "full frame"
    zoom = min(across, down)
    prop("fit", f"{zoom:.2f}x  ·  {bars}" if abs(zoom - 1) > 0.005 else f"1:1  ·  {bars}")


def show_match() -> None:
    """the film's frames against the screen's: matched when each is shown the same number of times"""
    fps_text = xbmc.getInfoLabel("Player.Process(videofps)")
    m = re.search(r"@\s*([\d.]+)", xbmc.getInfoLabel("System.ScreenResolution"))
    fps, hz = number(fps_text), number(m.group(1)) if m else 0
    if not fps or not hz:
        return
    times = round(hz / fps)
    matched = abs(hz / fps - times) < 0.002
    verdict = "not matched: expect judder"
    if matched:
        verdict = f"matched ({times}x)" if times > 1 else "matched"
    prop("match", f"{m.group(1)} Hz for {fps_text} fps  ·  {verdict}")
    prop("match.bad", "" if matched else "1")


def show_system() -> None:
    prop("mhz", f"{whole(read(CPU_CLOCK)) // 1000} MHz")
    prop("temp", f"SoC {number(read(SOC)) / 1000:.0f} °C  ·  GPU {number(read(GPU)) / 1000:.0f} °C")
    memory = fields("/proc/meminfo")
    kodi, free, total = fields("/proc/self/status").get("VmRSS"), memory.get("MemAvailable"), memory.get("MemTotal")
    if kodi and free and total:
        prop("mem", f"Kodi {whole(kodi) // 1024} MB  ·  {whole(free) // 1024} of {whole(total) // 1024} MB free")


def main() -> None:
    token = str(time.time())
    HOME.setProperty("sd.st.token", token)
    monitor, live = xbmc.Monitor(), Live()
    tick, closed_since = 0, None
    prop("live", "1")
    while not monitor.abortRequested():
        if HOME.getProperty("sd.st.token") != token:
            return                      # a newer copy took over
        if xbmc.getCondVisibility("Window.IsVisible(playerprocessinfo)"):
            closed_since = None
        else:
            closed_since = closed_since or time.time()
            if time.time() - closed_since > 2:
                break
        decoder = fields("/sys/class/vdec/vdec_status")
        live.show(decoder)
        show_decoder(decoder)
        show_size(decoder)
        show_match()
        show_system()
        if tick % SLOW == 0:
            show_output()
            show_tv()
            show_wifi()
            show_host()
            show_release()
        tick += 1
        monitor.waitForAbort(1)
    HOME.clearProperty("sd.st.live")


main()
