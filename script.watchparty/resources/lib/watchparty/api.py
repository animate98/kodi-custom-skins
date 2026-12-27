"""Nuvio's account and watch party calls. The sign-in is approved on a phone; the session is kept in one private file.

The party calls aren't in Nuvio's public API docs, so they can change: every call fails softly with an ApiError.
Wire format from NuvioMedia/NuvioTVSmart js/core/party/partyApi.js (GPL-3.0)."""
from __future__ import annotations

import base64
import http.client
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.request
import uuid
from typing import Any

HOST = "api.nuvio.tv"
KEY = "sb_publishable_1Clq8rlTVACkdcZuqr6_AD__xUUC_EN"          # Nuvio's public app key (in their docs), not a secret
LINK = "https://nuvio.tv/link"
INVITE = "https://nuvio.tv/party/"


class ApiError(Exception):
    def __init__(self, what: str, status: int = 0) -> None:
        super().__init__(what)
        self.status = status


def post(path: str, body: dict[str, Any], token: str | None = None, timeout: float = 15) -> Any:
    headers = {"apikey": KEY, "Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(f"https://{HOST}{path}", json.dumps(body).encode("utf-8"), headers, method="POST")
    name = path.split("?")[0].rsplit("/", 1)[-1]
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
        return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        raise ApiError(f"{name}: {e.code} {reason(e)}"[:200], e.code) from e
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise ApiError(f"{name}: {type(e).__name__}") from e


def reason(error: urllib.error.HTTPError) -> str:
    """what the server says went wrong; "" when it says nothing readable"""
    try:
        said = json.loads(error.read())
        return said.get("message") or said.get("msg") or said.get("error") or ""
    except (AttributeError, OSError, ValueError, http.client.HTTPException):
        return ""


def first(rows: Any) -> dict[str, Any]:
    """a call's answer: the first of its rows, or the answer itself"""
    if isinstance(rows, list):
        return rows[0] if rows else {}
    return rows or {}


class Session:
    """the signed-in account: tokens, the chosen profile and this box's own id. Never logged."""

    def __init__(self, folder: str) -> None:
        self.path = os.path.join(folder, "session.json")
        self.lock = threading.RLock()
        try:
            with open(self.path, encoding="utf-8") as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            self.data = {}
        if not self.data.get("device"):
            self.data["device"] = str(uuid.uuid4())

    def save(self) -> None:
        with self.lock:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            fd = os.open(self.path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.data, f)
            os.replace(self.path + ".new", self.path)

    @property
    def signed_in(self) -> bool:
        return bool(self.data.get("refresh"))

    @property
    def device(self) -> str:
        return self.data["device"]

    @property
    def profile(self) -> dict[str, Any]:
        return self.data.get("profile") or {}

    def choose(self, profile: dict[str, Any]) -> None:
        with self.lock:
            self.data["profile"] = profile
            self.save()

    def sign_out(self) -> None:
        with self.lock:
            self.data = {"device": self.data["device"]}
            self.save()

    def keep(self, tokens: dict[str, Any]) -> None:
        with self.lock:
            self.data["access"] = tokens["access_token"]
            self.data["refresh"] = tokens.get("refresh_token") or self.data.get("refresh")
            claims = self.data["access"].split(".")[1]              # (a JWT's middle part)
            self.data["exp"] = json.loads(base64.urlsafe_b64decode(claims + "=" * (-len(claims) % 4)))["exp"]
            self.save()

    def token(self) -> str:
        with self.lock:
            if not self.signed_in:
                raise ApiError("signed out", 401)
            if self.data.get("exp", 0) - time.time() < 120:
                try:
                    self.keep(post("/auth/v1/token?grant_type=refresh_token", {"refresh_token": self.data["refresh"]}))
                except ApiError as e:
                    if e.status in (400, 401, 403):        # signed out elsewhere: ask again
                        self.sign_out()
                    raise
            return self.data["access"]

    def rpc(self, name: str, **params: Any) -> Any:
        return post("/rest/v1/rpc/" + name, params, self.token())

    # ---- sign-in ------------------------------------------------------------------------------------------------
    def start_sign_in(self) -> dict[str, Any]:
        nonce = secrets.token_urlsafe(32)
        started = first(post("/rest/v1/rpc/start_device_login_session",
                             {"p_device_nonce": nonce, "p_redirect_base_url": LINK, "p_device_type": "tv",
                              "p_device_name": "Kodi"}))
        if not started.get("device_code") or not started.get("user_code"):
            raise ApiError("sign-in: no code")
        return {"nonce": nonce, "device": started["device_code"], "code": started["user_code"],
                "url": started.get("verification_uri") or LINK, "full": started.get("verification_uri_complete") or LINK,
                "every": max(3, int(started.get("poll_interval_seconds") or 3))}

    def check_sign_in(self, started: dict[str, Any]) -> str:
        """pending | approved (and signed in) | anything else: over"""
        said = first(post("/rest/v1/rpc/poll_tv_login_session", {"p_code": started["device"],
                                                                     "p_device_nonce": started["nonce"]}))
        if said.get("status") == "approved":
            self.keep(post("/functions/v1/tv-logins-exchange", {"code": started["device"], "device_nonce": started["nonce"]}))
        return said.get("status") or "expired"

    def profiles(self) -> list[dict[str, Any]]:
        """the account's profiles, each with a picture others can load"""
        rows = self.rpc("sync_pull_profiles") or []
        try:
            faces = {a.get("id"): a.get("storage_path") for a in post("/rest/v1/rpc/get_avatar_catalog", {}) or []}
        except ApiError:                        # (the names will do)
            faces = {}
        out = []
        for p in rows:
            url = p.get("avatar_url") or ""
            if not url.startswith(f"https://{HOST}/storage/v1/object/"):
                path = faces.get(p.get("avatar_id"))
                url = f"https://{HOST}/storage/v1/object/public/avatars/{path.lstrip('/')}" if path else ""
            out.append({"index": p.get("profile_index"), "name": (p.get("name") or "Nuvio").strip()[:40],
                        "avatar": url[:512], "color": p.get("avatar_color_hex") or ""})
        return out

    # ---- rooms --------------------------------------------------------------------------------------------------
    def me(self) -> dict[str, Any]:
        p = self.profile
        return {"p_device_id": self.device, "p_display_name": p.get("name") or "Kodi",
                "p_avatar_url": p.get("avatar") or None, "p_avatar_color": p.get("color") or None}

    def as_profile(self, name: str, **params: Any) -> Any:
        index = self.profile.get("index")
        params.update(self.me())
        if index is not None:
            try:
                return self.rpc(name, p_profile_index=int(index), **params)
            except ApiError as e:
                if e.status != 404:             # a server without the parameter doesn't know the function
                    raise
        return self.rpc(name, **params)

    def create(self, media: dict[str, Any]) -> Any:
        return self.as_profile("watch_party_create", p_media=media, p_playback=None)

    def join(self, code: str) -> Any:
        return self.as_profile("watch_party_join", p_code=code)

    def preview(self, code: str) -> Any:
        return self.rpc("watch_party_preview", p_code=code)

    def party(self, name: str, party: str, **params: Any) -> Any:
        return self.rpc("watch_party_" + name, p_party_id=party, p_device_id=self.device, **params)

    def clock(self) -> int:
        return int(self.rpc("watch_party_clock"))
