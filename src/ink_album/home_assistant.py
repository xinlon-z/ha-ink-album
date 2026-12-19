"""Handle device wake events and commit playback only after a panel acknowledgement."""

import asyncio
import logging

import aiohttp
from aiohttp import web

from . import frame
from .config import FALLBACK, HA, RESULT, ROOT, SAMPLE, TOKEN, clock
from .images import compute, paint

logger = logging.getLogger(__name__)


async def send(session, path, payload):
    async with session.post(HA + path, json=payload) as resp:
        resp.raise_for_status()
        return await resp.text()


def refresh_due(settings, timestamp):
    # Account for Wi-Fi association jitter around a five-minute wake boundary.
    elapsed = timestamp - settings["refreshed_at"]
    return settings["interval"] == 5 or elapsed < 0 or elapsed + 30 >= settings["interval"] * 60


class Bridge:
    def __init__(self, album):
        self.album = album
        self.online = False

    async def set_enabled(self, enabled):
        if not self.online:
            raise web.HTTPServiceUnavailable(text="Home Assistant is offline")

        entity = FALLBACK
        target = "off" if enabled else "on"
        async with aiohttp.ClientSession(
            headers={"Authorization": "Bearer " + TOKEN},
            timeout=aiohttp.ClientTimeout(total=8),
        ) as session:
            if enabled:
                for sensor in (SAMPLE, RESULT):
                    async with session.get(HA + "/states/" + sensor) as resp:
                        if resp.status != 200:
                            raise web.HTTPConflict(
                                text="Check the configured entity: " + sensor
                            )
            await send(session, "/services/automation/turn_" + target, {"entity_id": entity})
            async with session.get(HA + "/states/" + entity) as resp:
                if (await resp.json()).get("state") != target:
                    raise web.HTTPConflict(text="Could not switch the fallback automation")
        self.album.put(
            enabled=enabled,
            pending=None,
            result="Waiting for device" if enabled else "Climate mode",
        )

    async def deliver(self, session, sample):
        s = self.album.settings()
        parts = sample.split()
        if len(parts) != 3 or sample == s.get("seen"):
            return
        t, h = map(float, parts[:2])
        if not (-50 <= t <= 150 and 0 <= h <= 100):
            return
        reading = [f"{t:.1f}", f"{h:.1f}"]
        now = clock()
        self.album.put(
            reading=reading, seen=sample, sampled=now.strftime("%m/%d %H:%M:%S"), pending=None
        )
        if not s["enabled"]:
            return
        ids = [r["id"] for r in self.album.photos()]
        if not ids:
            tpl = (
                (ROOT / "fallback.jinja")
                .read_text()
                .replace("trigger.to_state.state", repr(" ".join(reading)))
            )
            picture = await send(session, "/template", {"template": tpl})
            await send(session, "/services/esphome/e_paper_42_draw", {"picture": picture})
            self.album.put(result="Climate frame sent")
            return
        if s["pick"] not in ids and not refresh_due(s, now.timestamp()):
            await send(
                session, "/services/esphome/e_paper_42_bitmap", dict(block=-1, pixels=sample)
            )
            self.album.put(result="Sample only")
            return
        i = self.album.select(s, ids)
        src, c = self.album.entry(i)
        im = await compute(paint, src, c, s["style"], reading, now)
        if not self.album.settings()["enabled"]:
            return
        buf = frame.pack(im)
        for b in range(30):
            await send(
                session,
                "/services/esphome/e_paper_42_bitmap",
                dict(block=b, pixels=buf[b * 1000 : b * 1000 + 1000].hex()),
            )
        self.album.put(
            pending=i,
            pending_at=now.timestamp(),
            pending_time=now.strftime("%m/%d %H:%M"),
            result="Frame sent, awaiting refresh",
        )

    def confirm(self, value):
        s = self.album.settings()
        if not s["enabled"] or value in ("unknown", "unavailable", ""):
            return
        if value == "No frame or OTA" and s["result"] == "Sample only":
            return  # Older firmware ignores the early-sleep hint.
        if value in ("Refresh timeout", "No BUSY pulse", "Power on timeout", "No frame or OTA"):
            self.album.put(pending=None, result=value)
            return
        if value == "Refresh complete" and s.get("pending"):
            i = s["pending"]
            self.album.put(
                last=i,
                refreshed_at=s.get("pending_at", clock().timestamp()),
                sent=s.get("pending_time", s["sent"]),
                pending=None,
                queue=[x for x in s["queue"] if x != i],
                pick=None if s["pick"] == i else s["pick"],
                result="Refresh complete",
            )
        else:
            self.album.put(
                result={"Refreshing": "Refreshing", "Refresh complete": "Refresh complete"}.get(
                    value, value
                )
            )

    async def listen(self):

        token = TOKEN
        async with aiohttp.ClientSession(
            headers={"Authorization": "Bearer " + token},
            timeout=aiohttp.ClientTimeout(total=10),
        ) as session:
            while True:
                try:
                    async with session.ws_connect(
                        "ws://supervisor/core/websocket", heartbeat=30
                    ) as ws:
                        await ws.receive_json()
                        await ws.send_json(dict(type="auth", access_token=token))
                        if (await ws.receive_json())["type"] != "auth_ok":
                            raise RuntimeError("auth")
                        await ws.send_json(
                            dict(id=1, type="subscribe_events", event_type="state_changed")
                        )
                        if not (await ws.receive_json()).get("success"):
                            raise RuntimeError("subscribe")
                        self.online = True
                        logger.info("Connected to Home Assistant")
                        async for msg in ws:
                            event = msg.json().get("event", {}).get("data", {})
                            entity = event.get("entity_id")
                            value = (event.get("new_state") or {}).get("state", "")
                            if entity == RESULT:
                                self.confirm(value)
                            if entity == SAMPLE:
                                try:
                                    await asyncio.wait_for(self.deliver(session, value), 17)
                                except Exception as err:
                                    logger.warning(
                                        "Delivery failed: %s (status %s)",
                                        type(err).__name__,
                                        getattr(err, "status", None),
                                    )
                                    self.album.put(
                                        result="Delivery failed. Retrying on next wake.",
                                        pending=None,
                                    )
                except Exception as err:
                    logger.warning(
                        "Disconnected: %s (status %s)",
                        type(err).__name__,
                        getattr(err, "status", None),
                    )
                self.online = False
                await asyncio.sleep(5)
