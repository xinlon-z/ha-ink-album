"""Handle device wake events and commit playback only after a panel acknowledgement."""

import asyncio
import logging
import re
from zoneinfo import ZoneInfoNotFoundError

import aiohttp
from aiohttp import web

from . import frame
from .config import FALLBACK, HA, RESULT, ROOT, SAMPLE, TOKEN, clock, set_timezone
from .images import compute, paint

logger = logging.getLogger(__name__)


async def send(session, path, payload):
    async with session.post(HA + path, json=payload) as resp:
        resp.raise_for_status()
        return await resp.text()


ACK_WINDOW = 120
TAG = re.compile(r"v2-[0-9a-f]{8}")


def deadline(settings):
    if settings.get("scheduled_interval") == settings["interval"]:
        return settings["next_due"]
    return settings["refreshed_at"] + settings["interval"] * 60


def refresh_due(settings, timestamp):
    # Choose the nearest five-minute wake, without accumulating clock drift.
    return (
        not settings["refreshed_at"]
        or settings["interval"] == 5
        or timestamp < settings["refreshed_at"]
        or timestamp + 150 >= deadline(settings)
    )


def next_deadline(settings, timestamp, manual):
    step = settings["interval"] * 60
    target = deadline(settings)
    if (
        manual
        or not settings["refreshed_at"]
        or timestamp < settings["refreshed_at"]
        or timestamp - target > 165
    ):
        return timestamp + step
    return target + step


class Bridge:
    def __init__(self, album):
        self.album = album
        self.online = False
        self._expiry = None

    def _expire(self, sample):
        s = self.album.settings()
        if s.get("pending") and s.get("seen") == sample:
            self.album.put(pending=None, result="Refresh timeout")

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
        try:
            t, h = map(float, parts[:2])
        except ValueError:
            return
        if not (-50 <= t <= 150 and 0 <= h <= 100):
            return
        reading = [f"{t:.1f}", f"{h:.1f}"]
        now = clock()
        self.album.put(
            reading=reading, seen=sample, sampled=now.strftime("%m/%d %H:%M:%S"), pending=None
        )
        if not s["enabled"]:
            return
        ids = self.album.ids()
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
        tag = parts[2] if TAG.fullmatch(parts[2]) else ""
        prefix = tag + ":" if tag else ""
        buf = frame.pack(im)
        for b in range(30):
            await send(
                session,
                "/services/esphome/e_paper_42_bitmap",
                dict(block=b, pixels=prefix + buf[b * 1000 : b * 1000 + 1000].hex()),
            )
        self.album.put(
            pending=i,
            pending_view=dict(style=s["style"], crop=c, reading=reading, time=now.isoformat()),
            pending_tag=tag,
            pending_interval=s["interval"],
            pending_due=next_deadline(s, now.timestamp(), s["pick"] == i),
            pending_at=now.timestamp(),
            pending_time=now.strftime("%m/%d %H:%M"),
            result="Frame sent, awaiting refresh",
        )

        if self._expiry:
            self._expiry.cancel()
        # Use the same deadline for missing and late replies, including render and transfer.
        remaining = ACK_WINDOW - (clock().timestamp() - now.timestamp())
        self._expiry = asyncio.get_running_loop().call_later(
            max(0, min(remaining, ACK_WINDOW)), self._expire, sample
        )

    def confirm(self, value):
        s = self.album.settings()
        if not s["enabled"] or value in ("unknown", "unavailable", ""):
            return
        message, _, suffix = value.rpartition(" ")
        tagged = TAG.fullmatch(suffix)
        if tagged:
            if not s.get("pending") or suffix != s.get("pending_tag"):
                return
            value = message
        elif s.get("pending") and s.get("pending_tag") and value != "No frame or OTA":
            return
        if (
            s.get("pending")
            and not 0 <= clock().timestamp() - s.get("pending_at", 0) <= ACK_WINDOW
        ):
            self.album.put(pending=None, result="Refresh timeout")
            return
        if value == "No frame or OTA" and s["result"] == "Sample only":
            return  # Older firmware ignores the early-sleep hint.
        if value in ("Refresh timeout", "No BUSY pulse", "Power on timeout", "No frame or OTA"):
            self.album.put(pending=None, result=value)
            return
        if value == "Refresh complete" and not s.get("pending"):
            if s["result"] == "Climate frame sent" or s["result"] == "Refreshing":
                self.album.put(result=value)
            return
        if value == "Refresh complete":
            i = s["pending"]
            if not self.album.contains(i):
                self.album.put(pending=None, result="Photo removed")
                return
            logger.info("Refresh confirmed (%s)", "tagged" if tagged else "legacy")
            self.album.put(
                last=i,
                panel_view=s.get("pending_view"),
                pending_view=None,
                next_due=s.get("pending_due", s["pending_at"] + s["interval"] * 60),
                scheduled_interval=s.get("pending_interval", s["interval"]),
                refreshed_at=s.get("pending_at", clock().timestamp()),
                sent=s.get("pending_time", s["sent"]),
                pending=None,
                queue=[x for x in s["queue"] if x != i],
                pick=None if s["pick"] == i else s["pick"],
                result="Refresh complete",
            )
        else:
            self.album.put(result=value)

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
                        try:
                            async with session.get(
                                HA + "/config", timeout=aiohttp.ClientTimeout(total=3)
                            ) as response:
                                response.raise_for_status()
                                set_timezone((await response.json())["time_zone"])
                        except (
                            aiohttp.ClientError,
                            TimeoutError,
                            KeyError,
                            TypeError,
                            ValueError,
                            ZoneInfoNotFoundError,
                        ):
                            logger.warning(
                                "Cannot read HA time zone. Keeping the previous clock."
                            )
                        if self.album.settings().get("pending"):
                            self.album.put(pending=None, result="Refresh timeout")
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
