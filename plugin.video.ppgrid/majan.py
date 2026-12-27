"""Majan Custom's rows (skin.majan.custom, tools/make_mj_rows.py; grid.py's mj_row and mj_list routes).

    home     spot  the spotlight's five: well rated, unwatched, new ones each day (daylight.pool)
             cont  Continue watching: films and episodes (hub.continue_items)
             x1..  the user's Xperience layout, in its order (hub_live.py's layout.json; without a link, the collections
                   the helper ships with, as far as TMDb / Trakt can fill them): folders, or a list's titles
    movies   mspot tonight's surprise: twenty from the day's random draw from Trending / Popular (grid.py's surprise), unwatched
             m1..  POV's own Movies menu, one row per entry, in its order (with the user's changes to that menu)
    tv       tspot the same, series
             t1..  POV's own TV Shows menu; t18 Recently watched episodes
             (what was started, Next up and In progress, is only in Home's Continue watching)
    folder   f1..  one Xperience folder (Window(Home) mj.folder = its key): a row per list in it

One row loads at a time (Kodi 22 RC crashes when several add-on Pythons start together). The skin's timer takes the row
named in mj.next.<section>, sets mj.busy and the row's mj.key.<row>; begin() names the row after it, done() lets go.
On Window(Home), per row:  mj.r.<row>.title / .sub / .kind (folders | titles) / .no (01, 02 ...)   mj.n.<row> = how many
titles it got; a row with 0 is hidden by the skin.
"""
import datetime
import re
import struct
from urllib.parse import parse_qsl, quote, urlencode

import xbmc
import xbmcgui

import daylight

HOME = xbmcgui.Window(10000)
ME, POV = "plugin://plugin.video.ppgrid/?", "plugin://plugin.video.pov/?"
SPOTLIGHT, SURPRISE, ROW, SEE_ALL_FROM = 5, 20, 20, 12
SLOTS = {"home": ("x", 24), "movies": ("m", 18), "tv": ("t", 18), "folder": ("f", 12)}     # as tools/make_mj_rows.py has them
HEROES = {"spot": "home", "mspot": "movies", "tspot": "tv"}
UNNAMED = (*HEROES, "cont")              # not one of the rows with a number and a name
FIRST = {**HEROES, "f1": "folder"}
SOURCES = {"trakt": "Trakt", "tmdb": "TMDb", "mdblist": "MDBList"}
NAMES = {"Up Coming": "Upcoming", "Because You Watched...": "Because you watched"}
LAST_EPISODES = "t18"
count = [0]


def get(k):
    return HOME.getProperty(f"mj.{k}")


def put(k, v):
    HOME.setProperty(f"mj.{k}", v) if v else HOME.clearProperty(f"mj.{k}")


# ---- the rows of a section --------------------------------------------------------------------------------------------
def section(row):
    if row in UNNAMED:
        return HEROES.get(row, "home")
    return next((s for s, (letter, _n) in SLOTS.items() if re.fullmatch(letter + r"\d+", row)), "home")


def order(sec):
    letter, n = SLOTS[sec]
    return [h for h, s in HEROES.items() if s == sec] + (["cont"] if sec == "home" else []) + [f"{letter}{i}" for i in range(1, n + 1)]


def used(row):
    return row in UNNAMED or bool(get(f"r.{row}.title"))


def cat_row(title, typ, cat):
    tv = typ == "series"
    q = urlencode({"t": typ, "c": cat})
    return {"title": title, "kind": "titles", "tv": tv, "list": q, "open": f"{ME}mode=mj_list&{q}&name={quote(title)}" + ("&media=tvshows" if tv else "")}


def lines():
    """Home's rows as Xperience has them, or the collections the helper ships with"""
    import hub
    import hub_live
    d = hub_live.load() if hub.xp_base() else None
    if d:
        return d["lines"], d.get("personal", {})
    return hub.hub()["collections"], None


def folders(line, personal):
    """a line's folders, with the lists that can be filled: [(folder, its name, its picture, its lists)]"""
    from hub_rules import native
    out = []
    for f in line.get("folders", []):
        name, art, tabs = f["title"], f.get("coverImageUrl") or "", f["tabs"]
        if f["personal"]:                       # follows what was watched: named by Xperience, or not there
            p = (personal or {}).get(f["key"])
            if not p or not p.get("label"):
                continue
            name, art = p["label"], p.get("art", "")
            tabs = [t for t, kind in zip(tabs, ("", "director", "writer")) if kind in p["tabs"]]
        elif personal is None:                  # no link
            tabs = [t for t in tabs if native(t[0], t[1])]
        if tabs:
            out.append((f, name, art, tabs))
    return out


def home_rows():
    rows, (all_lines, personal) = [], lines()
    for n, ln in enumerate(all_lines):
        if ln.get("row"):
            rows.append(cat_row(ln["title"], *ln["row"]))
        else:
            some = folders(ln, personal)
            if some:
                rows.append({"title": ln["title"], "kind": "folders", "sub": str(len(some)), "list": f"line={n}"})
    return rows


def folder_rows():
    all_lines, personal = lines()
    for ln in all_lines:
        for f, _name, _art, tabs in folders(ln, personal):
            if f["key"] == get("folder"):
                for k, v in logo(f, make=True).items():
                    put(f"folder.{k}", v)
                return [dict(cat_row(label, t, c), sub="TV shows" if t == "series" else "Movies") for t, c, label in tabs]
    return []


def logo(f, make=False):
    """a streaming service's logo for the pages' header, as on Six Degrees: TMDb's, fitted to a dark page (hub.service_logo; make:
    fetch it when it isn't there yet), else Xperience's white one. logow = how wide it may be, so that a long, flat one and a
    square one look as big as each other: the skin has a place for each step of 20"""
    import os

    import hub
    from hub_rules import LOGO_NETWORK, streaming_service
    svc = streaming_service(f["tabs"])
    if not svc:
        return {"logo": "", "logow": "", "xplogo": ""}
    path = os.path.join(hub.LOGOS, svc + "_night.png")
    if make and svc in LOGO_NETWORK:
        hub.service_logo(svc)
    try:
        with open(path, "rb") as png:
            head = png.read(24)
        w, h = int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
        wide = min((5600 * w / h) ** 0.5, 48 * w / h)
        return {"logo": path, "logow": str(max(60, min(240, int(-(-wide // 20) * 20)))), "xplogo": ""}
    except (OSError, ZeroDivisionError):
        return {"logo": "", "logow": "", "xplogo": f.get("titleLogoUrl") or ""}


def words(name):
    """POV's menu names, written as the skin writes: Latest Releases -> Latest releases"""
    name = NAMES.get(name, name)
    return (name[:1] + name[1:].lower()).replace("tv shows", "TV shows")


def pov_rows(tv):
    from caches.navigator_cache import navigator_cache
    from modules.kodi_utils import local_string
    from modules.menu_lists import main_menus
    menu = "TVShowList" if tv else "MovieList"
    standard = {str(i.get("name")) for i in main_menus.get(menu, [])}
    rows, last = [], None
    for item in navigator_cache.currently_used_list(menu) or []:
        mode, name = item.get("mode", ""), local_string(item.get("name", ""))
        if str(item.get("name")) in standard:          # (a renamed one keeps its name)
            name = words(name)
        params = {k: v for k, v in item.items() if k not in ("iconImage", "isFolder")}
        row = {"title": name, "kind": "titles", "tv": tv, "open": POV + urlencode(dict(params, name=name)),
               "list": urlencode({k: v for k, v in params.items() if k != "name"})}
        if item.get("action") in ("in_progress_movies", "in_progress_tvshows"):      # Home's Continue watching has these
            continue
        if mode in ("build_movie_list", "build_tvshow_list"):
            row["tv"] = mode == "build_tvshow_list"
            row["sub"] = SOURCES.get(str(item.get("action", "")).split("_")[0], "Your history")
        elif mode == "navigator.because_you_watched":
            row.update(sub="Your history", open="")
        elif mode == "build_last_episode":
            last = dict(row, sub="Your history")
            continue
        else:                                   # (genres, years, networks: no titles. Next up, episodes in progress: Continue watching)
            continue
        rows.append(row)
    if not tv:
        return rows
    n = SLOTS["tv"][1] - 1
    return rows[:n] + [{}] * (n - len(rows)) + ([last] if last else [])


def publish(sec):
    """a section starts afresh: its rows' names, none of them loaded yet"""
    rows = {"home": home_rows, "movies": lambda: pov_rows(False), "tv": lambda: pov_rows(True), "folder": folder_rows}[sec]()
    slots = [r for r in order(sec) if r not in UNNAMED]
    for n, slot in enumerate(slots):
        r = rows[n] if n < len(rows) else {}
        for k in ("title", "sub", "kind", "list", "open"):
            put(f"r.{slot}.{k}", r.get(k, ""))
        put(f"r.{slot}.tv", "1" if r.get("tv") else "")
    for slot in order(sec):
        put(f"n.{slot}", "")
    number(sec)


def number(sec):
    n = 0
    for row in order(sec):
        if row not in UNNAMED and used(row) and get(f"n.{row}") != "0":
            n += 1
            put(f"r.{row}.no", f"{n:02d}")


# ---- one after another -------------------------------------------------------------------------------------------------
def begin(row, key):
    count[0] = 0
    if key != get(f"key.{row}"):
        return
    if row in FIRST and get(f"new.{FIRST[row]}"):       # (set by the skin: a new day, or a page just opened)
        put(f"new.{FIRST[row]}", "")
        publish(FIRST[row])
    sec = section(row)
    rows = order(sec)
    if get("busy") not in (row, ""):            # still at it from before a skin reload: another row has the turn now
        return
    first = next(r for r, s in FIRST.items() if s == sec)
    if get(f"new.{sec}"):                       # a row left over from before the section starts afresh: from the top
        put(f"next.{sec}", first)
        return
    after = rows[rows.index(row) + 1:] if row in rows else []
    # (the skin clears the keys of a section that starts afresh; its lists are empty then, whatever n.<row> still says)
    put(f"next.{sec}", next((r for r in after if used(r) and not (get(f"n.{r}") and get(f"key.{r}"))), ""))


def done(row, key):
    now = get(f"key.{row}")
    if key != now:                              # Home was loaded again meanwhile: the queue belongs to the row's next request
        if not now and get("busy") == row:      # (there is none yet: only the page it was on has gone)
            put("busy", "")
        return
    sec = section(row)
    put(f"n.{row}", str(count[0]))
    number(sec)
    if sec == "folder" and count[0]:            # where the page puts its focus: where you were, else the first row
        me = str(9610 + int(row[1:]))
        if get("folder.back") == me or not get("folder.back") and not get("folder.placed"):
            put("folder.placed", "1")
            put("folder.at", str(max(0, int(get("folder.pos") or 1) - 1)) if get("folder.back") == me else "0")
            put("folder.ready", me)
    if not get(f"next.{sec}"):                  # most of them empty (no internet?): again when Home opens next
        got = [get(f"n.{r}") for r in order(sec) if used(r)]
        if sec != "folder" and got.count("0") * 2 > len(got):
            put("day", "")
    if get("busy") not in (row, ""):
        return
    if get(f"next.{sec}") == row:               # begin() failed: not the same row again and again
        put(f"next.{sec}", "")
    if get("again.row") and not get("next.home"):
        put("next.home", get("again.row"))
        put("again.row", "")
    if get("busy") in (row, ""):
        put("busy", "")


ROWS_AT = {"x": 9300, "m": 9410, "t": 9510, "f": 9610}      # tools/make_mj_rows.py: a row's list is that plus its number


def marked(control, typ, tmdb):
    """a title in that list was marked (the skin's long press): the list again, Continue watching too"""
    now = datetime.datetime.now().strftime("%H%M%S")
    cid = int(control) if control.isdigit() else 0
    if cid in (9310, 9320):                     # the show page: from the top, back to the same place (as after playing something)
        for a, b in (("s", "Container(9310).CurrentItem"), ("season", "Container(9320).ListItem.Season"), ("e", "Container(9320).CurrentItem")):
            HOME.setProperty(f"sd.series.back.{a}", xbmc.getInfoLabel(b))
        HOME.setProperty("sd.series.focus", str(cid))
        HOME.setProperty("sd.series.stamp", f"{tmdb}.{now}")
        put("played", "1")
        return
    row = "cont" if cid == 9120 else next((f"{k}{cid - at}" for k, at in ROWS_AT.items() if 0 < cid - at <= dict(SLOTS.values())[k]), "")
    if not row:                                 # a page's list; Home's Continue watching when Home opens next
        put(f"again.{cid}", now)
        put("again.9300", now) if typ in ("movie", "episode") and cid == 9322 else None
        put("played", "1")
        return
    if row != "cont" and typ != "tvshow":
        put("again.row", "cont")                # (after this one: done)
    put(f"next.{section(row)}", row)


PICK = "Press OK and the row runs, slows down and stops at one of its titles."


def finish(row, items):
    """what a row shows of a list: its first titles, then See all"""
    items = list(items)[:ROW]
    count[0] += len(items)
    url = get(f"r.{row}.open")
    if url and len(items) >= SEE_ALL_FROM:
        li = xbmcgui.ListItem("See all")
        li.setProperties({"terminus": "yes", "open": url})
        whole_list(li, row, url)
        items.append((ME + "mode=noop", li, False))
        import moments
        if row != LAST_EPISODES and moments.on():
            li = xbmcgui.ListItem("Pick one for me")
            li.setProperties({"terminus": "yes", "pick": "yes", "plotline": PICK})
            li.getVideoInfoTag().setPlot(PICK)
            items.append((ME + "mode=noop&pick=1", li, False))
    return items


# ---- the whole list: See all, a genre, a folder with one list (the skin's Custom_1160_Grid.xml) ------------------------
PAGE = 20
lengths = {}                    # list -> how many titles each of its own pages has (this Python is kept between calls)


def whole_list(li, row, url, title="", kicker=""):
    """what the skin needs to open it as pages of 20; nothing for POV's other menus (they open in Kodi's own window)"""
    q = dict(parse_qsl(url.partition("?")[2]))
    mode = q.pop("mode", "")
    if mode == "mj_list":
        tv = q.get("t") == "series"
        base = {"t": q.get("t"), "c": q.get("c")}
    elif mode in ("build_movie_list", "build_tvshow_list") and q.get("action"):
        tv = mode == "build_tvshow_list"
        base = dict({k: v for k, v in q.items() if k not in ("name", "iconImage", "new_page")}, run=mode)
    else:
        return
    if tv:
        base["media"] = "tvshows"
    kind = "TV shows" if tv else "Movies"
    in_folder = bool(row) and section(row) == "folder"
    sub = get(f"r.{row}.sub") if row and not in_folder else ""
    title = title or get(f"r.{row}.title")
    sub = kind if kicker or in_folder else sub
    li.setProperties({"grid": ME + "mode=mj_page&" + urlencode(base), "gridtitle": title,
                      "gridkicker": kicker or (get("folder.title") if in_folder else "") or kind,
                      "gridsub": "" if sub.lower() in title.lower() else sub})
    if in_folder:
        li.setProperties({f"grid{k}": get(f"folder.{k}") for k in ("logo", "logow", "xplogo")})


def person_list(li, person, name, tv):
    """See all of someone's films or shows"""
    base = {"person": person}
    if tv:
        base["media"] = "tvshows"
    li.setProperties({"grid": ME + "mode=mj_page&" + urlencode(base), "gridtitle": name, "gridkicker": "", "gridsub": "TV shows" if tv else "Movies"})


def cut(key, page, fetch):
    """page n, 20 titles, of a list whose own pages are of any length (POV: 20 from TMDb, up to 250 from Trakt, the user's
    own number for the personal ones). fetch(n) -> (titles, is there a page after it). -> (titles, more, how many in all or 0)"""
    known = lengths.setdefault(key, [])
    if page == 1:
        known.clear()
    start, out, at, n, more = (page - 1) * PAGE, [], 0, 0, True
    while more and len(out) < PAGE:
        n += 1
        if n < len(known) and at + known[n - 1] <= start:       # (not the last one known: what follows it isn't known)
            at += known[n - 1]
            continue
        titles, more = fetch(n)
        if not titles:
            more = False
        known[n - 1:n] = [len(titles)]
        out += titles[max(0, start - at):]
        at += len(titles)
    return out[:PAGE], more or len(out) > PAGE, 0 if more else at


def page_done(slot, page, more, total, pages):
    """tell the skin: this panel has page n, is there one before and after it, how many in all (when that is known)"""
    k = int(slot)
    if get(f"g.p.{k}") != str(page):            # turned on in the meantime
        return
    put(f"g.next.{k}", str(page + 1) if more else "")
    put(f"g.prev.{k}", str(page - 1) if page > 1 else "")
    if total:
        pages = -(-total // PAGE)
        if pages <= 99:                         # ("20,001 titles", as TMDb counts a whole genre, helps nobody)
            put("g.total", str(total))
    if pages and pages <= 99:
        put("g.pages", str(max(pages, page + 1 if more else page)))
    put(f"g.at.{k}", str(page))
    if more and page == 1 and get("g.cur") == str(k):           # as the list opens: page 2 after page 1, not beside it
        put(f"g.p.{(k + 1) % 3}", "2")


# ---- what goes in them ------------------------------------------------------------------------------------------------
def spec(row):
    return dict(parse_qsl(get(f"r.{row}.list")))


def spotlight():
    """more than it shows: watched ones and those without a picture drop out"""
    return daylight.pool("majan spotlight", 14, shortest=60, longest=None)


def folder_items(n):
    all_lines, personal = lines()
    out = []
    for f, name, art, tabs in folders(all_lines[n], personal):
        li = xbmcgui.ListItem(name)
        li.setArt({"thumb": art, "icon": art})
        if len(tabs) == 1:                      # one list: straight to it
            li.setProperty("open", cat_row(name, tabs[0][0], tabs[0][1])["open"])
            whole_list(li, "", li.getProperty("open"), name)
            li.setProperties({f"grid{k}": v for k, v in logo(f).items()})
        else:
            li.setProperty("folder", f["key"])
            li.setProperties(logo(f))
        out.append((ME + "mode=noop&key=" + f["key"], li, False))
    count[0] += len(out)
    return out


def because_watched(params, build):
    """POV's Because you watched as those titles (build(ids) = POV's items), each opening what POV suggests from it"""
    from menus import navigator
    got, real = [], navigator.add_item
    navigator.add_item = lambda _h, url, li, folder=True: got.append(url) if folder else None
    try:
        nav = navigator.Navigator(dict(params))
        nav._end_directory = lambda: None
        nav.because_you_watched()
    finally:
        navigator.add_item = real
    urls = {}
    for url in got:
        i = dict(parse_qsl(url.partition("?")[2])).get("tmdb_id")
        if i and len(urls) < ROW:
            urls.setdefault(str(i), url)
    items = build(list(urls))
    for _u, li, _f in items:
        i = li.getUniqueID("tmdb") or li.getVideoInfoTag().getUniqueID("tmdb")
        li.setProperty("open", urls.get(str(i), ""))
        whole_list(li, "", li.getProperty("open"), li.getLabel(), "Because you watched")
    return items


LOGO = "https://image.tmdb.org/t/p/"
LOGO_BOX = (672, 270)           # twice the skin's 336 x 135: sharp in 4K
LOGO_DIR = "special://profile/addon_data/plugin.video.ppgrid/titles/"
TITLE_FONT = "special://home/addons/skin.majan.custom/fonts/MajanDisplay-ExtraBold.ttf"
TITLE_SIZE, TITLE_WIDTH = 64, 704 * 0.98        # the skin's display_64 and spot_text_w (a little to spare)
widths = {}                     # character -> its width at that size


def read_widths():
    """the title font's own widths: its cmap (format 4) and hmtx tables"""
    import xbmcvfs
    with open(xbmcvfs.translatePath(TITLE_FONT), "rb") as f:
        font = f.read()

    def u(at, n=1):
        got = struct.unpack_from(f">{n}H", font, at)
        return got[0] if n == 1 else got

    tables = {font[at:at + 4]: struct.unpack_from(">I", font, at + 8)[0] for at in range(12, 12 + 16 * u(4), 16)}
    em, metrics, hmtx = u(tables[b"head"] + 18), u(tables[b"hhea"] + 34), tables[b"hmtx"]
    cmap = tables[b"cmap"]
    subs = [cmap + struct.unpack_from(">I", font, cmap + 8 + 8 * i)[0] for i in range(u(cmap + 2))]
    sub = next(at for at in subs if u(at) == 4)
    n = u(sub + 6) // 2
    ends, starts = u(sub + 14, n), u(sub + 16 + 2 * n, n)
    deltas, offsets = u(sub + 16 + 4 * n, n), u(sub + 16 + 6 * n, n)
    for i in range(n):
        for c in range(starts[i], min(ends[i], 0xFFFE) + 1):
            glyph = c
            if offsets[i]:
                glyph = u(sub + 16 + 6 * n + 2 * i + offsets[i] + 2 * (c - starts[i]))
                if not glyph:
                    continue
            glyph = (glyph + deltas[i]) & 0xFFFF
            widths[chr(c)] = u(hmtx + 4 * min(glyph, metrics - 1)) * TITLE_SIZE / em


def two_lines(title):
    """a spotlight's title, cut to two lines with a "…" when it needs more (Kodi's text boxes only cut)"""
    if not widths:
        read_widths()

    def fits(text):
        lines, at = 1, 0.0
        for word in text.split():
            wide = sum(widths.get(c, TITLE_SIZE) for c in word)
            space = widths.get(" ", 0) if at else 0
            if at and at + space + wide > TITLE_WIDTH:
                lines, at, space = lines + 1, 0.0, 0
            at += space + wide
        return lines <= 2

    if fits(title):
        return title
    parts = title.split()
    while len(parts) > 1 and not fits(" ".join(parts).rstrip(" ,;:-–—&") + "…"):
        parts.pop()
    return " ".join(parts).rstrip(" ,;:-–—&") + "…"


def short_titles(items):
    for _u, li, _f in items:
        try:
            li.setProperty("shorttitle", two_lines(li.getVideoInfoTag().getTitle() or li.getLabel()))
        except Exception:                       # (another font, or none: the skin shows the whole title)
            return


def find_logo(kind, tmdb, lang):
    """TMDb's drawing of a title's name, as on its poster: in your language, else English, else one without a language"""
    from indexers.tmdb_api import get_tmdb
    data = get_tmdb(f"/3/{kind}/{tmdb}/images?include_image_language={lang},en,null")
    if not isinstance(data, dict):
        raise RuntimeError("no answer")                                # (so that it isn't kept)
    logos = [x for x in data.get("logos") or [] if x.get("file_path")]
    order = [lang, "en", None]
    logos.sort(key=lambda x: order.index(x.get("iso_639_1")) if x.get("iso_639_1") in order else 3)       # (best voted first within one)
    return {"path": logos[0]["file_path"] if logos else ""}


def fit_logo(path):
    """a logo without the empty space around it (it would sit too far from the edges) and as large as it is shown: small, so that it
    changes together with the picture. Made once, in LOGO_DIR. No Pillow (Android, Windows ...): TMDb's own"""
    import io
    import os
    import urllib.request
    import xbmcvfs
    path = re.sub(r"\.svg$", ".png", path)
    name = path.strip("/")
    mine = xbmcvfs.translatePath(LOGO_DIR + name)
    if os.path.exists(mine):
        os.utime(mine)                                                  # (still in use: tidy_logos)
        return LOGO_DIR + name
    try:
        from PIL import Image
        with urllib.request.urlopen(f"{LOGO}original{path}", timeout=8) as answer:
            img = Image.open(io.BytesIO(answer.read())).convert("RGBA")
        img = img.crop(img.getchannel("A").point(lambda a: 255 if a > 128 else 0).getbbox())     # (None, all of it, when it is empty)
        img.thumbnail(LOGO_BOX, Image.LANCZOS)
        os.makedirs(os.path.dirname(mine), exist_ok=True)
        img.save(mine + ".new", "PNG")
        os.replace(mine + ".new", mine)
        return LOGO_DIR + name
    except Exception:
        return f"{LOGO}w500{path}"


def tidy_logos(days=30):
    """throw away the ones not shown for a month"""
    import os
    import time
    import xbmcvfs
    folder = xbmcvfs.translatePath(LOGO_DIR)
    try:
        for name in os.listdir(folder):
            if time.time() - os.path.getmtime(folder + name) > days * 86400:
                os.remove(folder + name)
    except OSError:
        pass


def title_logos(items, tv):
    """the spotlights' titles in their own lettering (art clearlogo), for the bottom corner of the picture; which one is kept for a week"""
    from concurrent.futures import ThreadPoolExecutor
    from caches.main_cache import cache_object
    from modules import settings
    kind, lang = "tv" if tv else "movie", settings.get_language().split("-")[0]

    def one(item):
        li = item[1]
        try:
            tmdb = li.getUniqueID("tmdb") or li.getVideoInfoTag().getUniqueID("tmdb")
            path = cache_object(find_logo, f"mj_logo_{kind}_{tmdb}_{lang}", [kind, tmdb, lang], expiration=168)["path"]
            if path:
                li.setArt({"clearlogo": fit_logo(path)})
        except Exception:
            pass                                                        # (the title is beside the picture anyway)

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(one, items))
    tidy_logos()


def tidy_episodes(items):
    """POV writes "SHOW: 1x02 - Title" as an episode's title; the cards have the show and the number already"""
    for _u, li, _f in items:
        tag = li.getVideoInfoTag()
        title = re.sub(r"^.*?\d+x\d+ - ", "", re.sub(r"\[/?[A-Z]+[^\]]*\]", "", tag.getTitle()))
        tag.setTitle(title)
        li.setLabel(title)
