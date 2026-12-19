"""Replay scheduling and report edge cases with the release payload."""

from datetime import datetime
from unittest.mock import AsyncMock, patch


async def verify_reliability(root):
    from ink_album import config
    from ink_album import home_assistant as ha
    from ink_album.storage import Album

    config.set_timezone("America/New_York")
    zone = config.clock().tzinfo
    assert datetime(2026, 1, 1, tzinfo=zone).utcoffset().total_seconds() == -18000
    assert datetime(2026, 7, 1, tzinfo=zone).utcoffset().total_seconds() == -14400
    config.set_timezone("Asia/Shanghai")
    for cycle in (297, 300, 303):
        for interval in (30, 60, 180, 1440):
            origin = 1000000
            s = dict(interval=interval, refreshed_at=origin)
            count = 0
            for n in range(1, 600):
                stamp = origin + n * cycle
                if ha.refresh_due(s, stamp):
                    count += 1
                    assert abs(stamp - origin - count * interval * 60) <= 154
                    s.update(
                        next_due=ha.next_deadline(s, stamp, False),
                        scheduled_interval=interval,
                        refreshed_at=stamp,
                    )
            assert count > 0
    s = dict(interval=60, refreshed_at=2000)
    assert ha.refresh_due(s, 100)
    assert ha.next_deadline(s, 10000, False) == 13600
    assert ha.next_deadline(s, 3000, True) == 6600

    album = Album(root / "replay.sqlite")
    bridge = ha.Bridge(album)
    src = (config.ROOT / "samples/coffee.jpg").read_bytes()
    i, j = [album.add(name, (src, b"")) for name in ("first", "second")]
    album.put(enabled=True)
    sender = ha.send
    try:
        ha.send = AsyncMock()
        await bridge.deliver(None, "21 42 v2-01234567")
        chunks = ha.send.await_args_list
        assert len(chunks) == 30
        assert all(
            c.args[2]["pixels"].startswith("v2-01234567:") and len(c.args[2]["pixels"]) == 2012
            for c in chunks
        )
        for wrong in (
            "Refresh complete",
            "Refresh complete v2-12345678",
            "Refresh timeout v2-12345678",
        ):
            bridge.confirm(wrong)
            assert album.settings()["pending"] == i and album.settings()["last"] is None
        assert ha.ACK_WINDOW == 120
        stamp = album.settings()["pending_at"]
        with patch.object(ha, "clock", return_value=datetime.fromtimestamp(stamp + 119)):
            bridge.confirm("Refresh complete v2-01234567")
        assert album.settings()["last"] == i
        bridge.confirm("Refresh complete v2-01234567")
        assert album.settings()["last"] == i
        await bridge.deliver(None, "22 43 v2-abcdef01")
        stamp = album.settings()["pending_at"]
        with patch.object(ha, "clock", return_value=datetime.fromtimestamp(stamp + 121)):
            bridge.confirm("Refresh complete v2-abcdef01")
        assert album.settings()["result"] == "Refresh timeout" and album.settings()["last"] == i
        await bridge.deliver(None, "22 43 v2-abcdef02")
        album.edit("remove", j, {})
        bridge.confirm("Refresh complete v2-abcdef02")
        assert album.settings()["last"] == i and album.settings()["pending"] is None
        album.put(pending=i)
        bridge._expire("different")
        assert album.settings()["pending"] == i
        bridge._expire(album.settings()["seen"])
        assert album.settings()["pending"] is None
        album.put(pending=99, pending_at=1, pending_tag="")
        bridge.confirm("Refresh complete")
        assert album.settings()["last"] == i and album.settings()["result"] == "Refresh timeout"
    finally:
        ha.send = sender
        album.db.close()
