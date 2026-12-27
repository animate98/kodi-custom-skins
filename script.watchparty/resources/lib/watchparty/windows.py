"""The windows. Each is an XML of its own; a skin replaces one by having a file of the same name (README.md lists the
controls and properties they share), otherwise the plain ones in resources/skins/Default are used."""
from __future__ import annotations

import contextlib
from typing import TYPE_CHECKING, Any

import xbmcgui

if TYPE_CHECKING:
    from .app import App

BACK = (9, 10, 92, 216, 247, 257, 275, 61467, 61448)          # Kodi's numbers for Back, Escape and their like


class Base(xbmcgui.WindowXMLDialog):
    """app: app.App; fill() shows the state, press(control, item) handles OK"""
    first = 0

    def setup(self, app: App, **more: Any) -> Base:
        self.app, self.ready, self.shown, self.result = app, False, {}, None
        self.__dict__.update(more)
        return self

    def onInit(self) -> None:
        self.ready = True
        self.fill()
        if self.first:
            with contextlib.suppress(RuntimeError):         # (a skin's window may have no such control)
                self.setFocusId(self.first)

    def refresh(self) -> None:
        if self.ready:
            with contextlib.suppress(RuntimeError):         # (it is closing)
                self.fill()

    def put(self, **props: Any) -> None:
        for name, value in props.items():
            value = "" if value is None else str(value)
            if self.shown.get(name) != value:
                self.shown[name] = value
                self.setProperty("wp." + name, value)

    def rows(self, control: int, rows: list[dict[str, Any]]) -> None:
        """rows: dicts of label, label2, art, and properties; the place in the list is kept"""
        if self.shown.get(control) == rows:
            return
        self.shown[control] = rows
        try:
            shown_in = self.getControl(control)
        except RuntimeError:                    # (a skin's window may have no such list)
            return
        items = []
        for row in rows:
            li = xbmcgui.ListItem(row.get("label", ""), row.get("label2", ""), offscreen=True)
            li.setArt({k: v for k, v in (row.get("art") or {}).items() if v})
            li.setProperties({k: str(v) for k, v in row.items() if k not in ("label", "label2", "art")})
            items.append(li)
        at = shown_in.getSelectedPosition()
        shown_in.reset()
        shown_in.addItems(items)
        if 0 < at < len(items):
            shown_in.selectItem(at)

    def picked(self, control: int) -> dict[str, Any] | None:
        at, rows = self.getControl(control).getSelectedPosition(), self.shown.get(control) or []
        return rows[at] if 0 <= at < len(rows) else None

    def onAction(self, action: xbmcgui.Action) -> None:
        if action.getId() in BACK:
            self.close()

    def onClick(self, control: int) -> None:
        self.press(control)

    def fill(self) -> None:
        pass

    def press(self, control: int) -> None:
        pass


class Home(Base):
    CODE, TITLE, ACCOUNT, ROOMS = 100, 101, 102, 200
    first = 100

    def fill(self) -> None:
        self.put(**self.app.account_facts())
        self.rows(self.ROOMS, self.app.recent_rows())

    def press(self, control: int) -> None:
        self.result = {self.CODE: ("code",), self.TITLE: ("title",), self.ACCOUNT: ("account",)}.get(control)
        if control == self.ROOMS and self.picked(control):
            self.result = ("room", self.picked(control)["code"])
        if self.result:
            self.close()


class SignIn(Base):
    def fill(self) -> None:
        self.put(**self.app.sign_in_facts())


class RoomPage(Base):
    """a room before joining (preview) and after"""
    ACTIONS, MEMBERS = 300, 310
    first = 300

    def fill(self) -> None:
        facts = self.app.room_facts(self)
        if facts is None:
            self.close()
            return
        self.put(**facts)
        self.rows(self.MEMBERS, self.app.member_rows(self))
        self.rows(self.ACTIONS, self.app.action_rows(self))

    def press(self, control: int) -> None:
        row = self.picked(control) if control in (self.ACTIONS, self.MEMBERS) else None
        if row:
            self.app.act(self, row)


class PlayerPanel(RoomPage):
    pass
