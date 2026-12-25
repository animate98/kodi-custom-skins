"""The windows. Each is an XML of its own; a skin replaces one by having a file of the same name (README.md lists the
controls and properties they share), otherwise the plain ones in resources/skins/Default are used."""
import xbmcgui

BACK = (9, 10, 92, 216, 247, 257, 275, 61467, 61448)
STOPPED = 13


class Base(xbmcgui.WindowXMLDialog):
    """app: service.App; fill() shows the state, press(control, item) handles OK"""
    first = 0

    def setup(self, app, **more):
        self.app, self.ready, self.shown, self.result = app, False, {}, None
        self.__dict__.update(more)
        return self

    def onInit(self):
        self.ready = True
        self.fill()
        if self.first:
            try:
                self.setFocusId(self.first)
            except RuntimeError:
                pass

    def refresh(self):
        if self.ready:
            try:
                self.fill()
            except RuntimeError:            # closing
                pass

    def put(self, **props):
        for k, v in props.items():
            v = "" if v is None else str(v)
            if self.shown.get(k) != v:
                self.shown[k] = v
                self.setProperty("wp." + k, v)

    def rows(self, control, rows):
        """rows: dicts of label, label2, art, and properties; the place in the list is kept"""
        if self.shown.get(control) == rows:
            return
        self.shown[control] = rows
        try:
            c = self.getControl(control)
        except RuntimeError:
            return
        items = []
        for r in rows:
            i = xbmcgui.ListItem(r.get("label", ""), r.get("label2", ""), offscreen=True)
            i.setArt({k: v for k, v in (r.get("art") or {}).items() if v})
            i.setProperties({k: str(v) for k, v in r.items() if k not in ("label", "label2", "art")})
            items.append(i)
        at = c.getSelectedPosition()
        c.reset()
        c.addItems(items)
        if 0 < at < len(items):
            c.selectItem(at)

    def picked(self, control):
        c = self.getControl(control)
        at, rows = c.getSelectedPosition(), self.shown.get(control) or []
        return rows[at] if 0 <= at < len(rows) else None

    def onAction(self, action):
        if action.getId() in BACK:
            self.close()

    def onClick(self, control):
        self.press(control)

    def fill(self):
        pass

    def press(self, control):
        pass


class Home(Base):
    CODE, TITLE, ACCOUNT, ROOMS = 100, 101, 102, 200
    first = 100

    def fill(self):
        self.put(**self.app.account_facts())
        self.rows(self.ROOMS, self.app.recent_rows())

    def press(self, control):
        self.result = {self.CODE: ("code",), self.TITLE: ("title",), self.ACCOUNT: ("account",)}.get(control)
        if control == self.ROOMS and self.picked(control):
            self.result = ("room", self.picked(control)["code"])
        if self.result:
            self.close()


class SignIn(Base):
    def fill(self):
        self.put(**self.app.sign_in_facts())


class RoomPage(Base):
    """a room before joining (preview) and after"""
    ACTIONS, MEMBERS = 300, 310
    first = 300

    def fill(self):
        facts = self.app.room_facts(self)
        if facts is None:
            return self.close()
        self.put(**facts)
        self.rows(self.MEMBERS, self.app.member_rows(self))
        self.rows(self.ACTIONS, self.app.action_rows(self))

    def press(self, control):
        row = self.picked(control) if control in (self.ACTIONS, self.MEMBERS) else None
        if row:
            self.app.act(self, row)


class PlayerPanel(RoomPage):
    pass
