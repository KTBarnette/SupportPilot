"""Synthetic two-connection live smoke using the loopback app; prints measurements only."""

import argparse
import asyncio
import json
import time
import wave
from pathlib import Path

import httpx
from websockets.asyncio.client import connect

ORIGIN = "http://127.0.0.1:8765"


async def exercise(browser, clip, previous):
    with wave.open(str(clip), "rb") as source:
        assert (
            source.getnchannels(),
            source.getsampwidth(),
            source.getframerate(),
        ) == (1, 2, 24000)
        pcm = source.readframes(source.getnframes())
    response = await browser.post("/api/sessions", headers={"Origin": ORIGIN})
    response.raise_for_status()
    assert len(response.json()["history"]) == previous
    cookie = browser.cookies["supportpilot_session"]
    async with asyncio.timeout(28):
        async with connect(
            "ws://127.0.0.1:8765/api/voice",
            origin=ORIGIN,
            additional_headers={"Cookie": f"supportpilot_session={cookie}"},
            proxy=None,
        ) as socket:
            ready = json.loads(await socket.recv())
            assert ready["type"] == "ready", ready.get("message", ready.get("type"))
            assert len(ready["history"]) == previous
            committed = None

            async def capture():
                nonlocal committed
                await socket.send("start")
                for offset in range(0, len(pcm), 3840):
                    await socket.send(pcm[offset : offset + 3840])
                    await asyncio.sleep(0.08)
                committed = time.monotonic()
                await socket.send("commit")

            task = asyncio.create_task(capture())
            count = early = 0
            final = ""
            try:
                async for raw in socket:
                    event = json.loads(raw)
                    kind = event["type"]
                    if kind in {"error", "turn_error"}:
                        raise RuntimeError(event["message"])
                    if kind == "partial":
                        count += 1
                        early += committed is None
                    elif kind == "final":
                        final = event["text"]
                    elif kind == "answer":
                        assert final
                        elapsed = round((time.monotonic() - committed) * 1000)
                        print(
                            f"{clip.name}: {len(pcm) / 48000:.2f}s audio; {count} deltas ({early} before commit); final and answer received; commit to answer {elapsed} ms; restored {previous} messages",
                            flush=True,
                        )
                        assert count > 0 and early > 0
                        return event["text"]
            finally:
                await task
    raise RuntimeError("Missing answer")


async def main(first: Path, second: Path):
    async with httpx.AsyncClient(base_url=ORIGIN, trust_env=False) as browser:
        await exercise(browser, first, 0)
        answer = await exercise(browser, second, 2)
        assert "blue" in answer.casefold()
        print("Second answer correctly recalled the synthetic reference color.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    args = parser.parse_args()
    asyncio.run(main(args.first, args.second))
