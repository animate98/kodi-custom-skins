#!/usr/bin/env python3
"""Six Degrees Custom's Player stats page: skin.sixdegrees.custom/1080i/DialogPlayerProcessInfo.xml

    PLAYER · STATS FOR NERDS                                                         ● LIVE
    Resident Evil
    RESIDENT EVIL 2026 2160P ... (the release)
    VIDEO BITRATE · LIVE                                                            40 Mb/s
    26.1 Mb/s     ▁▃▅▇▆▅▄▃▅▆▇█▆▅▃▂▃▅▆▇▅▄▃▅▆▇▆▅▄▃▅▆▇▆▅▄▃▂▃▅▆▇▆▅▄▃▅▆▇▅▄▃▅▆▇▆▅
    1-min avg · peak · low
    ● VIDEO              ● DISPLAY · HDMI            ● NETWORK
    ● AUDIO                                          ● SYSTEM

Kodi's VideoPlayer.VideoBitrate is the file's header value and never changes: the live numbers come from
scripts/stats.py (started by this page, stopped a moment after it closes), which reads the box's decoder, HDMI
output, Wi-Fi and system once a second into Window(Home) properties sd.st.*. The bar graph is the last minute of
the decoder's input: 60 bars, each a full-height image squashed to its level (0-12) by a conditional zoom.

Run from the repo root:  python3 tools/make_sd_stats.py
"""
from __future__ import annotations

from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "skin.sixdegrees.custom/1080i/DialogPlayerProcessInfo.xml"
P = "Window(Home).Property(sd.st.{})"
BARS, LEVELS = 60, 12
GRAPH_X, GRAPH_R, GRAPH_BOTTOM, GRAPH_H = 560, 1856, 330, 120
PITCH = (GRAPH_R - GRAPH_X) // BARS
BAR_W = PITCH - 8
COLS = (64, 664, 1264)
COL_W, KEY_W, ROW_H = 560, 150, 36
TOP = 384


def p(k: str) -> str:
    return P.format(k)


def info(k: str, pre: str = "", post: str = "") -> str:
    return f"$INFO[{p(k)},{pre},{post}]" if (pre or post) else f"$INFO[{p(k)}]"


def row(key: str, value: str, visible: str = "true", colour: str = "$VAR[C_ink]", warn: str | None = None) -> str:
    """a key and its value; warn: a condition that shows the value in the warning colour instead"""
    def val(col: str, vis: str = "") -> str:
        return (f'<control type="label"><left>{KEY_W}</left><top>0</top><width>{COL_W - KEY_W}</width><height>{ROW_H}</height>'
                f'<aligny>center</aligny><font>semi_18</font><textcolor>{col}</textcolor><label>{value}</label>{vis}</control>')
    values = (val(colour) if not warn else
              val(colour, f"<visible>!{warn}</visible>") + "\n\t\t\t\t\t" + val("$VAR[C_l_dir]", f"<visible>{warn}</visible>"))
    return f'''				<control type="group"><width>{COL_W}</width><height>{ROW_H}</height><visible>{visible}</visible>
					<control type="label"><left>0</left><top>0</top><width>{KEY_W}</width><height>{ROW_H}</height><aligny>center</aligny><font>caps_18</font><textcolor>$VAR[C_ink2]</textcolor><label>{key}</label></control>
					{values}
					<control type="image"><left>0</left><top>{ROW_H - 1}</top><width>{COL_W}</width><height>1</height><texture colordiffuse="$VAR[C_hair]">common/white.png</texture></control>
				</control>'''


def head(title: str, colour: str, gap: bool = True) -> str:
    top = 14 if gap else 0
    return f'''				<control type="group"><width>{COL_W}</width><height>{40 + top}</height>
					<control type="image"><left>0</left><top>{top + 12}</top><width>16</width><height>16</height><texture colordiffuse="$VAR[C_card]">sd/disc_14.png</texture></control>
					<control type="image"><left>0</left><top>{top + 12}</top><width>16</width><height>16</height><texture colordiffuse="$VAR[C_{colour}]">sd/ring_18_5.png</texture></control>
					<control type="label"><left>28</left><top>{top}</top><width>{COL_W - 28}</width><height>40</height><aligny>center</aligny><font>capsxb_18</font><textcolor>$VAR[C_{colour}]</textcolor><label>{title}</label></control>
				</control>'''


def column(x: int, parts: list[str]) -> str:
    return f'''		<control type="grouplist">
			<left>{x}</left><top>{TOP}</top><width>{COL_W}</width><height>{1000 - TOP}</height>
			<orientation>vertical</orientation><itemgap>0</itemgap><usecontrolcoords>false</usecontrolcoords>
{chr(10).join(parts)}
		</control>'''


def bars() -> str:
    out = []
    for i in range(BARS):
        x = GRAPH_X + i * PITCH + (PITCH - BAR_W) // 2
        cx, k = x + BAR_W // 2, p(f"b{i}")
        anims = "".join(
            f'<animation type="Conditional" condition="String.IsEqual({k},{lv})" reversible="false"><effect type="zoom" start="100,{100 * lv / LEVELS:.2f}" end="100,{100 * lv / LEVELS:.2f}" center="{cx},{GRAPH_BOTTOM}" time="0"/></animation>'
            for lv in range(1, LEVELS))
        colour = "$VAR[C_ink]" if i == BARS - 1 else "$VAR[C_l_lead]"
        out.append(f'\t\t\t<control type="image"><left>{x}</left><top>{GRAPH_BOTTOM - GRAPH_H}</top><width>{BAR_W}</width><height>{GRAPH_H}</height>'
                   f'<texture colordiffuse="{colour}">common/white.png</texture><visible>!String.IsEmpty({k})</visible>{anims}</control>')
    return "\n".join(out)


def build() -> str:
    video = [head("Video", "l_lead", gap=False),
             row("Resolution", info("size") + "$INFO[Player.Process(videoscantype)]$INFO[Player.Process(videodar),  ·  ,:1]", "Player.HasVideo"),
             row("Frame rate", "$INFO[Player.Process(videofps),, fps]$INFO[Player.Process(deintmethod),  ·  deinterlace ,]", "Player.HasVideo"),
             row("Codec", "$VAR[OSD_FlagVideoCodec]$INFO[VideoPlayer.VideoBitrate,  ·  file average , kb/s]", "Player.HasVideo"),
             row("Decoder", "$INFO[Player.Process(videodecoder)]  ·  $VAR[OSD_DecoderType]" + info("dec.rate", "  ·  reports "), "Player.HasVideo"),
             row("Frames", info("dec.frames", "", " decoded") + info("dec.drops", "  ·  ", " dropped") + info("dec.errors", "  ·  ", " errors"),
                 f"!String.IsEmpty({p('dec.frames')})", warn=f"!String.IsEmpty({p('dec.bad')})"),
             row("Data", info("dec.frame", "this frame ") + info("dec.received", "  ·  ", " received"), f"!String.IsEmpty({p('dec.frame')})"),
             row("HDR", "$VAR[OSD_DynamicRange]", "Player.HasVideo"),
             row("", info("dvnote"), f"!String.IsEmpty({p('dvnote')})", "$VAR[C_l_dir]"),
             head("Audio", "l_co"),
             row("Stream", "$VAR[OSD_FlagAudio]$INFO[VideoPlayer.AudioLanguage,  ·  ,]$INFO[VideoPlayer.AudioBitrate,  ·  , kb/s]", "!String.IsEmpty(VideoPlayer.AudioCodec)"),
             row("Output", "Passthrough  ·  $INFO[Player.Process(audiodecoder)]$INFO[Player.Process(audiosamplerate),  ·  , Hz]", "String.StartsWith(Player.Process(audiodecoder),pt-)"),
             row("Output", "Decoded  ·  $INFO[Player.Process(audiodecoder)]$INFO[Player.Process(audiosamplerate),  ·  , Hz]$INFO[Player.Process(audiobitspersample),  ·  , bit]", "!String.IsEmpty(Player.Process(audiodecoder)) + !String.StartsWith(Player.Process(audiodecoder),pt-)"),
             row("Channels", "$INFO[Player.Process(audiochannels)]", "!String.IsEmpty(Player.Process(audiochannels))"),
             row("Subtitles", "$VAR[OSD_SubtitleValue]", "Player.HasVideo")]
    display = [head("Display · HDMI", "l_yg", gap=False),
               row("Mode", info("hdmi.mode") + info("hdmi.vic", "  ·  VIC "), f"!String.IsEmpty({p('hdmi.mode')})"),
               row("Refresh", info("match"), f"!String.IsEmpty({p('match')})", warn=f"!String.IsEmpty({p('match.bad')})"),
               row("Signal", info("hdmi.signal") + info("hdmi.range", "  ·  "), f"!String.IsEmpty({p('hdmi.signal')})"),
               row("Transfer", info("hdmi.eotf"), f"!String.IsEmpty({p('hdmi.eotf')})"),
               row("Scaling", info("size") + "  →  $INFO[System.ScreenWidth] × $INFO[System.ScreenHeight]" + info("fit", "  ·  "), f"!String.IsEmpty({p('size')})"),
               row("Link", info("hdmi.hdcp") + info("hdmi.allm", "  ·  ALLM "), f"!String.IsEmpty({p('hdmi.hdcp')})"),
               head("Your TV says", "l_yg"),
               row("HDR", info("tv.hdr"), f"!String.IsEmpty({p('tv.hdr')})"),
               row("Brightness", info("tv.nits", "about ", " nits peak (EDID)"), f"!String.IsEmpty({p('tv.nits')})"),
               row("Colour", info("tv.color", "up to "), f"!String.IsEmpty({p('tv.color')})"),
               row("4K modes", info("tv.modes"), f"!String.IsEmpty({p('tv.modes')})")]
    system = [head("Network", "l_dir", gap=False),
              row("Download", info("net"), f"!String.IsEmpty({p('net')})"),
              row("Buffer", "$INFO[Player.CacheLevel,Kodi's read-ahead cache ,% full]", "!String.IsEmpty(Player.CacheLevel)"),
              row("Wi-Fi", info("wifi"), f"!String.IsEmpty({p('wifi')})"),
              row("Source", info("host"), f"!String.IsEmpty({p('host')})"),
              row("Received", info("net.total"), f"!String.IsEmpty({p('net.total')})"),
              head("System", "l_route"),
              row("CPU", info("cpu", "", " of 8 cores") + info("mhz", "  ·  "), f"!String.IsEmpty({p('cpu')})"),
              row("Heat", info("temp"), f"!String.IsEmpty({p('temp')})"),
              row("Memory", info("mem"), f"!String.IsEmpty({p('mem')})"),
              row("GUI", "$INFO[System.FPS,, fps]  ·  $INFO[System.ScreenResolution]")]
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<!-- GENERATED by tools/make_sd_stats.py - edit that script, not this file. The Player stats page (see the script).
	Opened from the OSD "Player / Stats" button (Action(PlayerProcessInfo)); OK, Back or the same key closes it.
	5553 holds the focus so the modeless dialog receives OK / Back. -->
<window>
	<defaultcontrol always="true">5553</defaultcontrol>
	<onload>RunScript(special://skin/scripts/stats.py)</onload>
	<include content="Anim_SidePanel">
		<param name="offset" value="-80"/>
	</include>
	<controls>
		<control type="button" id="5553">
			<description>focus holder: OK closes</description>
			<include>SD_Hidden</include>
			<onclick>Dialog.Close(playerprocessinfo)</onclick>
			<onup>noop</onup><ondown>noop</ondown><onleft>noop</onleft><onright>noop</onright>
		</control>
		<!-- the film stays visible through a dark veil -->
		<control type="image">
			<left>0</left><top>0</top><width>1920</width><height>1080</height>
			<animation effect="fade" start="0" end="90" time="180">WindowOpen</animation>
			<animation effect="fade" start="90" end="0" time="120">WindowClose</animation>
			<animation effect="fade" start="90" end="90" time="0" condition="true">Conditional</animation>
			<texture colordiffuse="$VAR[C_ground]">common/white.png</texture>
		</control>
		<!-- header -->
		<control type="label"><left>64</left><top>50</top><width>1200</width><height>30</height><font>caps_20</font><textcolor>$VAR[C_ink2]</textcolor><label>Player  ·  stats for nerds</label></control>
		<control type="grouplist"><left>1256</left><top>50</top><width>600</width><height>30</height><orientation>horizontal</orientation><align>right</align><itemgap>10</itemgap><usecontrolcoords>true</usecontrolcoords>
			<visible>!String.IsEmpty({p('live')})</visible>
			<control type="image"><top>8</top><width>14</width><height>14</height><texture colordiffuse="$VAR[C_l_dir]">sd/disc_14.png</texture>
				<animation type="Conditional" condition="true" pulse="true"><effect type="fade" start="100" end="25" time="700" tween="sine" easing="inout"/></animation></control>
			<control type="label"><width>auto</width><height>30</height><font>capsxb_18</font><textcolor>$VAR[C_l_dir]</textcolor><label>Live</label></control>
			<control type="label"><width>auto</width><height>30</height><font>caps_18</font><textcolor>$VAR[C_ink3]</textcolor><label>  ·  every second, from the box's own drivers</label></control>
		</control>
		<control type="label"><left>64</left><top>86</top><width>1792</width><height>48</height><font>xb_34</font><textcolor>$VAR[C_ink]</textcolor><label>$VAR[OSD_Title]</label></control>
		<control type="label"><left>64</left><top>138</top><width>1792</width><height>30</height><font>reg_20</font><textcolor>$VAR[C_ink2]</textcolor><label>$VAR[OSD_StatsFile]{info("release", "  ·  ")}{info("host", "  ·  ")}</label></control>
		<!-- the live bitrate -->
		<control type="label"><left>64</left><top>196</top><width>480</width><height>30</height><font>capsxb_18</font><textcolor>$VAR[C_l_lead]</textcolor><label>Video bitrate  ·  live</label></control>
		<control type="grouplist"><left>60</left><top>222</top><width>480</width><height>96</height><orientation>horizontal</orientation><itemgap>10</itemgap><usecontrolcoords>true</usecontrolcoords>
			<control type="label"><width>auto</width><height>96</height><aligny>center</aligny><font>disp_76</font><textcolor>$VAR[C_ink]</textcolor><label>$INFO[{p('vbr')}]</label></control>
			<control type="label"><top>16</top><width>auto</width><height>80</height><aligny>center</aligny><font>semi_28</font><textcolor>$VAR[C_ink2]</textcolor><label>$INFO[{p('vbr.unit')}]</label></control>
		</control>
		<control type="label"><left>64</left><top>320</top><width>{GRAPH_X - 64 - 24}</width><height>30</height><font>reg_20</font><textcolor>$VAR[C_ink2]</textcolor><label>{info("vbr.stats")}</label></control>
		<!-- the last minute -->
		<control type="image"><left>{GRAPH_X}</left><top>{GRAPH_BOTTOM - GRAPH_H}</top><width>{GRAPH_R - GRAPH_X}</width><height>1</height><texture colordiffuse="$VAR[C_hair]">common/white.png</texture></control>
		<control type="image"><left>{GRAPH_X}</left><top>{GRAPH_BOTTOM - GRAPH_H // 2}</top><width>{GRAPH_R - GRAPH_X}</width><height>1</height><texture colordiffuse="$VAR[C_hair]">common/white.png</texture></control>
		<control type="label"><left>{GRAPH_R - 400}</left><top>{GRAPH_BOTTOM - GRAPH_H - 34}</top><width>400</width><height>28</height><align>right</align><font>semi_18</font><textcolor>$VAR[C_ink3]</textcolor><label>{info("scale", "", "  ·  the last minute")}</label></control>
{bars()}
		<control type="image"><left>{GRAPH_X}</left><top>{GRAPH_BOTTOM}</top><width>{GRAPH_R - GRAPH_X}</width><height>2</height><texture colordiffuse="$VAR[C_ink3]">common/white.png</texture></control>
		<!-- the details -->
{column(COLS[0], video)}
{column(COLS[1], display)}
{column(COLS[2], system)}
		<control type="label"><left>64</left><top>1010</top><width>900</width><height>24</height><font>caps_18</font><textcolor>$VAR[C_ink2]</textcolor><label>$LOCALIZE[31219]</label></control>
	</controls>
</window>
'''


if __name__ == "__main__":
    OUT.write_text(build())
    print("wrote", OUT.name)
