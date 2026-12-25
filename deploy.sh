#!/bin/sh
# Sync the skin to the CoreELEC box and restart Kodi (for testing; releases go through GitHub -> the Kodi repo).
# Restart, not ReloadSkin(): reloading the skin while an add-on's Python is running (e.g. POV still scraping)
# crashes Kodi 22 RC.
# Usage: ./deploy.sh [skin id]   (default skin.sixdegrees.custom; the box: KODI_HOST, or its address in local/kodi_host, which git ignores)
set -e
SKIN="${1:-skin.sixdegrees.custom}"
cd "$(dirname "$0")"
HOST="${KODI_HOST:-$(cat local/kodi_host 2>/dev/null || true)}"
[ -n "$HOST" ] || { echo "Which box? Set KODI_HOST, or put its address in local/kodi_host" >&2; exit 1; }

# A test copy is labelled just above the published version (1.0.6 -> 1.0.6.1): Kodi's add-on updates would
# otherwise replace a "1.0.0" test copy with the published one, and the next release still replaces this.
PUB=$(curl -fsS --max-time 10 https://animate98.github.io/kodi-custom-skins/addons.xml 2>/dev/null \
      | grep -o "<addon id=\"$SKIN\"[^>]*version=\"[^\"]*\"" | sed 's/.*version="\([^"]*\)"/\1/')
TMP=$(mktemp -d)
rsync -a --exclude '.DS_Store' "$SKIN/" "$TMP/$SKIN/"
if [ -n "$PUB" ]; then
  sed -i.bak "s/\(<addon id=\"$SKIN\"[^>]*version=\"\)[^\"]*\"/\1$PUB.1\"/" "$TMP/$SKIN/addon.xml" && rm -f "$TMP/$SKIN/addon.xml.bak"
fi
rsync -a --delete "$TMP/$SKIN/" "root@$HOST:/storage/.kodi/addons/$SKIN/"
rm -rf "$TMP"
[ -d "$SKIN/keymaps" ] && rsync -a "$SKIN/keymaps/" "root@$HOST:/storage/.kodi/userdata/keymaps/"
# only the deployed skin's keymaps (as its scripts/install_keymap.py keeps them): Passe-partout's OK router opens its
# window 1160, which in Six Degrees is the map
case "$SKIN" in
  skin.sixdegrees.custom) ssh -o BatchMode=yes "root@$HOST" 'rm -f /storage/.kodi/userdata/keymaps/nocturne_ok.xml /storage/.kodi/userdata/keymaps/daylight_ok.xml /storage/.kodi/userdata/keymaps/majan_ok.xml' ;;
  skin.passepartout.custom) ssh -o BatchMode=yes "root@$HOST" 'rm -f /storage/.kodi/userdata/keymaps/sixdegrees_home.xml /storage/.kodi/userdata/keymaps/daylight_ok.xml /storage/.kodi/userdata/keymaps/majan_ok.xml' ;;
  skin.daylight.custom) ssh -o BatchMode=yes "root@$HOST" 'rm -f /storage/.kodi/userdata/keymaps/nocturne_ok.xml /storage/.kodi/userdata/keymaps/sixdegrees_home.xml /storage/.kodi/userdata/keymaps/majan_ok.xml' ;;
  skin.majan.custom) ssh -o BatchMode=yes "root@$HOST" 'rm -f /storage/.kodi/userdata/keymaps/nocturne_ok.xml /storage/.kodi/userdata/keymaps/sixdegrees_home.xml /storage/.kodi/userdata/keymaps/daylight_ok.xml' ;;
esac
# POV loads Six Degrees Custom's fixes (plugin.video.ppgrid/pov_inject.py; the grid helper also checks on every call)
ssh -o BatchMode=yes "root@$HOST" 'f=/storage/.kodi/addons/plugin.video.ppgrid/pov_inject.py; [ -f $f ] && python3 $f >/dev/null || true'
ssh -o BatchMode=yes "root@$HOST" 'systemctl restart kodi'
echo "Deployed $SKIN to $HOST and restarted Kodi."
