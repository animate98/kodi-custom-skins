# Kodi Custom Skins

Four skins for Kodi 22 (made on CoreELEC), each its own way to find a film or series, with POV, TMDb and Trakt in place of
Kodi's own library. They are forks of [KarmaMole's skins](https://github.com/KarmaMole/kodi-skins), under the same licence
(GPL-2.0-or-later; see each skin's `LICENSE.txt`).

- **Six Degrees Custom**: a map of linked films
- **Majan Custom**: an index in big type
- **Daylight Custom**: picks that suit the time of day
- **Passe-partout Custom**: an exhibition

And **[Watch Party](#watch-party)**, an add-on to watch together with friends, for any skin.

To install them, or to move from the old address (`kodi-nocturne-custom`), see
[Install on Kodi](#install-on-kodi-for-anyone).

## Watch Party

`script.watchparty/` keeps a film or an episode in step with friends in another house: play, pause and jumps are shared,
everyone plays their own copy. Rooms are the ones of [Nuvio](https://github.com/NuvioMedia)'s apps, so friends can use
Kodi with this add-on, or Nuvio on their TV or phone. You sign in to a Nuvio account by scanning a code with a phone; no
password is typed in Kodi. It is unofficial: not made or endorsed by Nuvio, and as the room calls aren't part of Nuvio's
public API they may change without notice. The room rules are ported from Nuvio's apps, hence GPL-3.0-or-later. No chat,
and it never shares the address of your stream.

- **Majan Custom installs it by itself** and has its buttons (Home, a film's or series' page, the player). With another skin:
  Install from repository → **Kodi Custom Skins** → Program add-ons → Watch Party. The first time you open it, sign in to Nuvio.
- **Open it** from Kodi's add-ons, or from a skin: `NotifyAll(script.watchparty,open)`. While something plays,
  `NotifyAll(script.watchparty,player)` opens the panel over the film. For a room with a given title, set
  `watchparty.new.type` (movie / tvshow / episode), `.imdb` or `.tmdb`, `.title`, `.season`, `.episode` on `Window(Home)`,
  then `NotifyAll(script.watchparty,create)`.
- **What a skin can show** (`Window(Home)`): `watchparty.ready`, `watchparty.active`, `watchparty.code`,
  `watchparty.online`, `watchparty.value` ("2 in the room").
- **Its windows** work in any skin; a skin replaces one by having its own `wp_home.xml`, `wp_signin.xml`, `wp_room.xml` or
  `wp_player.xml`. `tools/make_party.py` writes the plain ones and Majan's from one layout, and lists the ids.
- **Choose my source** opens POV, or TMDb Helper; another add-on's address can be set in the settings.
- Everything runs in one service, and buttons only send it a message: Kodi 22 RC crashes when several add-on Pythons start
  together, or when an add-on that starts the film itself is opened with PlayMedia (so: `RunPlugin`).
- Kodi can't play slightly faster or slower while TrueHD or DTS-HD goes out untouched, so the add-on learns how long the
  box takes to start and to jump, and allows for it (`resources/lib/watchparty/follow.py`).

## Passe-partout Custom

`skin.passepartout.custom/` is Passe-partout 0.9.22 by KarmaMole with POV in place of the Kodi library: Home's
exhibition / Continue watching / the rest of the room, the Films and Series words (POV menus) and Search all come
from POV; Music is hidden. OK opens Kodi's info page, its Play runs POV, Back stops playback.

## Six Degrees Custom

`skin.sixdegrees.custom/` is Six Degrees 0.9.22 by KarmaMole with POV in place of the Kodi library. The map's four
lines come from TMDb through the grid helper (`plugin.video.ppgrid`, modes `sd_station` / `sd_line`): Up the
director's films, Right the lead actor's, Left the second star's, Down the same year and genre - most popular
first, released titles only, loaded one line at a time (Kodi 22 RC crashes when several add-on Pythons start
together). On a line, the focused film gets the white frame and its title, and the rest of the map steps back
(`tools/make_sd_map_focus.py`). Each line's label says how it is related (Directed by, Starring, With, More from), and
the remote's keys are explained at the bottom left (`tools/make_sd_map_text.py`, run before `make_sd_map_focus.py`).
Home has three
tabs: Home, Movies (where Kodi starts) and Series. The Home tab shows your collections from a Nuvio / Xperience
export (`tools/make_sd_hub.py`, data in `tools/data/`): each collection is a line of folder tiles, and a folder opens
the grid with its catalogs as tabs. A streaming service's folder shows that service's logo at the top: the grid helper
fetches it from TMDb once and keeps a day and a night version on the box (`addon_data/plugin.video.ppgrid/logos`,
never in the repo), with any part too dark or too pale for the theme recoloured; where that can't be made (Kodi without
Pillow, e.g. on Android) or TMDb has none (Shudder), Xperience's white logo tinted to the theme; else the folder's
name. With your own Xperience link
(Skin settings → Xperience link), everything below Continue Watching follows your Xperience layout - rows, folders, tab
order and covers - and is checked at startup and every 3 hours (`plugin.video.ppgrid/hub_live.py`); the link stays on
the box. Without one, Home shows the collections it ships with, the TMDb / Trakt ones only
(`plugin.video.ppgrid/hub_rules.py`). While something plays, the player's icons open the season's episodes or the other
copies, and a new copy carries on from the same point (`tools/make_sd_player.py`, `plugin.video.ppgrid/sd_player.py`). Movies and Series thread every POV list
on a vertical spine (`tools/make_sd_home.py`), each line its own list, loaded the first time you reach it and kept:
Up / Down change lines (instantly once loaded; each line keeps its place), Left / Right browse, OK boards the map,
Play/Pause or Info opens the station page, and resting 5 s on a title previews its four lines. Series board a
series map (Up: the creator). Index lists POV's film lists, each opening a 2 x 10 grid. Search
(`tools/make_sd_search.py`) looks for films and series at once, a row each, every title with its year, sorted by best
match, newest, most popular or highest rated; OK opens the station page. The
station page's Play runs POV and turns into the loading view, then POV's source picker in the skin's look
(`tools/make_sd_sources.py`); on a series, Open goes to the series page (`tools/make_sd_series.py`, data from
`plugin.video.ppgrid/series.py`): the show's backdrop washed into its own colour, one button to resume / start the
next episode, season posters (more than one season), the season's episodes, then cast and details. Night mode: Skin settings, first row
(`tools/night_colors.py skin.sixdegrees.custom`). Music is hidden. Shapes are drawn for the 4K GUI by
`tools/make_sd_4k.py` (run it after the other generators; needs Pillow and numpy). Kodi draws a bordered texture's
corners at one texel per skin unit (half the 4K screen's density), so the pass redraws every fixed-size shape at its
own size, lays out text-width buttons at 2x and shrinks them 50%, keeps one set of arrow badges, and ends with a list
of any rounded shape still drawn soft - new UI should leave that list empty. The OSD's Player stats page
(`tools/make_sd_stats.py`) shows live numbers that `scripts/stats.py` reads from the box while it is open: the
decoder's bitrate over the last minute, frames and drops, the HDMI output and what the TV supports, Wi-Fi and the
system. Home's Continue Watching line (`hub.continue_items`) is your Trakt playback progress - films and episodes
stopped part-way, which drop off once watched (80 %) - and Next Up: the next unwatched episode of each show watched in
the last 60 days (Trakt's progress; shows hidden from progress on Trakt are left out). POV's Up Next pop-up is a card in
the bottom-right corner (`1080i/episodes.xml`): the next episode's still and name; Play now goes on to it, Stop (or the
remote's Stop) ends the episode and goes to Home, Back hides the card and lets the episode end with nothing after it;
an ignored countdown goes on to the next episode. `tools/make_sd_4k.py` also applies two rules to every screen:
masked posters and backdrops are drawn "stretch" (Kodi crops a mask along with a "scale" image, squaring the corners
of an odd-shaped file), and the add-on lists keep their order without reloading on play / stop, with an empty folder
when their source is empty (instead of the root folder).

Six Degrees Custom's fixes to POV live in the grid helper, `plugin.video.ppgrid/sd_pov_hooks.py`, and wrap POV's
functions by name while it runs rather than editing its code: Back on Resume / Start over returns to the copies list on
the chosen copy; Up Next ignores a credits time of 0 (the credits databases' "no data") or one in the first half of the
episode, so it no longer opens at the start; stopping an episode yourself drops the queued next one (it played in a
loop); and the Up Next card gets the next episode's still. POV loads them through one import line at the top of its
`resources/lib/router.py`, which `pov_inject.py` adds; a POV update replaces that file, so the grid helper checks for
the line on every call (before any play) and `deploy.sh` runs it too. If a POV update renames something a fix wraps,
that fix turns off and says so in the log ("POV hook"); POV runs as it is.

## Daylight Custom

`skin.daylight.custom/` is Daylight 0.9.21 by KarmaMole with POV and Trakt in place of the Kodi library. Its colours follow
the clock (morning, afternoon, evening, night) and so does Home: the big pick and the first card are films whose running
time suits the time of day (before midnight, or your bedtime in Skin settings: only what still fits), then Continue watching
(Trakt) and Just released (rain or snow picks when a weather add-on is set in Kodi). The skin says which slot it is
(`DL_Slot` in `1080i/Includes_Daylight.xml`), `plugin.video.ppgrid/daylight.py` picks the films - TMDb's discover, unwatched
only, a new draw each day - and the rows load one after another. Home looks at the clock again every 10 minutes. OK opens
the info page everywhere, and its Play runs POV. Films and Shows open POV's menus; Search looks for films and series.
Music is hidden. POV's source picker, loading page and Up Next card have the skin's look (`tools/make_dl_sources.py`).
`tools/make_dl_4k.py` draws every rounded shape at the size it is used and twice the resolution, so edges stay sharp on a
4K screen: run it after changing the skin's shapes or `make_dl_sources.py` (a second run changes nothing).

## Majan Custom

`skin.majan.custom/` is Majan 1.0.23 by KarmaMole with POV, Trakt and TMDb in place of the Kodi library.

- **Home**: the spotlight (five unwatched, well rated films, new ones each day), Continue watching, then the rows of your
  Xperience (the link goes in Skin settings) in their order. A row of folders shows their covers; OK on a folder opens a page with a row for each of
  its lists, a streaming service's under its own logo. In a row of posters, the title in
  focus is written out below them and the rows under it make room. Without a link, Home shows the collections the helper ships with.
- **Movies** and **TV shows**: tonight's surprise at the top, in the spotlight's look: twenty films or series drawn at random from what is
  trending or popular, new ones each day, only ones that are out and you haven't watched. Below it POV's own menus as rows, in POV's order and with your changes to them (Trending, Popular,
  Because you watched ...; not its genres, years and networks). What you have started is only in
  Home's Continue watching. Empty rows are left out.
- **See all** opens the whole list, 20 posters to a page. Right on a row's last poster turns the page, Left on
  its first one turns back; arrows at the sides show which way there is more. Back returns to the row you came from.
- **A series** opens its own page: the info page's look, a button to go on where you were, its seasons, episodes, cast and details.
  A film or an episode opens the info page. Play runs POV.
- **The player**: the options at the bottom right are icons; the one in focus opens to its name and its choice. With POV, Episodes
  lists the season and Sources the other copies (a new copy carries on from the same second). Stats is a page of live numbers:
  bitrate over the last minute, video, audio, HDMI, network and system.

Search looks for films and shows. Music is hidden. `plugin.video.ppgrid/majan.py` fills the rows, one after another
(`1080i/Timers.xml`), because Kodi 22 RC can crash when several add-ons start together. After changing the skin, run these in this
order (each can be run again; nothing changes the second time):

- `tools/make_mj_rows.py` - the rows of Home, Movies, TV shows and the folder page; also Movies' and TV shows' spotlights, made from Home's
- `tools/make_mj_show.py` - the series page, from the info page's own parts
- `tools/make_mj_grid.py` - the whole lists, 20 titles to a page
- `tools/make_mj_sources.py` - POV's source picker, loading page and Up Next card in the skin's look
- `tools/make_mj_player.py` - the player's Episodes and Sources panels and the stats page
- `tools/make_mj_4k.py` - every frame, button and rounded corner at twice the resolution, sharp on a 4K screen
- `tools/make_mj_font.py` - an empty edge on the title font's letters: without it Kodi draws a thin line beside some of them in 4K

## Layout

- `skin.<name>.custom/` – the skin add-ons (installed to `/storage/.kodi/addons/` on the box)
  - `colors/defaults.xml` – color palette
  - `1080i/` – window and include XML
  - `media/` – textures
- `skin.passepartout.custom/keymaps/nocturne_ok.xml` – OK opens Kodi's info page in video lists; Back stops playback
  (the skin installs it itself via `Timers.xml` → `scripts/install_keymap.py`)
- `plugin.video.ppgrid/` – the helper the skins share: it fills their rows from POV, TMDb and Trakt
- `repository.nocturne.custom/` – the Kodi repository add-on (it keeps its first id, so installed copies can update); `tools/build_repo.py` + `.github/workflows/publish.yml`
  publish it with the skins to GitHub Pages on every push to `main`
- `deploy.sh` – syncs a skin and its keymaps to the box over SSH and restarts Kodi

## Deploy

```sh
echo <your box's address> > local/kodi_host   # once; git ignores it
./deploy.sh skin.majan.custom                 # without a name: Six Degrees
KODI_HOST=<another box> ./deploy.sh skin.majan.custom
```

Requires SSH key login as `root` on the CoreELEC box.

## Install on Kodi (for anyone)

Install through the Kodi repository, not from GitHub's "Code → Download ZIP" or a folder in this repo: the
`addon.xml` files here say `1.0.0`, and only the repository's zips carry the real, current version.

1. Kodi → Settings → System → Add-ons → turn on **Unknown sources**.
2. Settings → File manager → Add source → `https://animate98.github.io/kodi-custom-skins/` (name it e.g. `skins`).
3. Add-ons → Install from zip file → `skins` → `repository.nocturne.custom.zip`.
4. Add-ons → Install from repository → **Kodi Custom Skins** → Look and feel → Skin → pick one. Kodi installs the
   helper and every other add-on it needs with it (TMDb Helper, Skin Variables, with Majan also Watch Party). Only POV
   (`plugin.video.pov`) must already be installed and set up. Not needed: Xperience, a Nuvio account (only for Watch Party).
5. Settings → Interface → Skin → the one you picked.

**"Failed to install a dependency" / an error about `plugin.video.ppgrid` or `script.watchparty`?** The skin was installed
from its own zip; Kodi then doesn't look in this repository for what it needs. Don't install those one by one: do steps
2–4, with *Install from repository* for the skin. If POV is missing, Kodi says the same: install POV first.

**Coming from the old address (`kodi-nocturne-custom`)?** It no longer updates. Do steps 2 and 3 once: the new repository
takes the old one's place, your skins and their settings stay, and updates carry on. Then remove the old source in File manager.

Every push to `main` publishes new versions (`1.0.<run number>`) of all add-ons; Kodi picks them up with its
normal add-on updates (or Add-ons → My add-ons → … → Check for updates).

**Stuck on an old build?** (e.g. a skin installed from a zip by hand): do steps 2–4 above; installing from
the repository replaces it with the current version, and from then on it updates itself.
