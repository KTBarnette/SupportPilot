import asyncio
import io
import re
import wave
from contextlib import suppress

MAX_WAV_BYTES = 2_000_000


class PlaybackError(Exception):
    pass


MAX_SPOKEN_CHARACTERS = 800
SPOKEN_CONTINUATION = "The full answer is available in the conversation."


def spoken_excerpt(text):
    if len(text) <= MAX_SPOKEN_CHARACTERS:
        return text
    ceiling = MAX_SPOKEN_CHARACTERS - len(SPOKEN_CONTINUATION) - 1
    complete = [match.end() for match in re.finditer(r"[.!?](?=\s|$)", text[:ceiling])]
    if not complete:
        return SPOKEN_CONTINUATION
    return f"{text[: complete[-1]].strip()} {SPOKEN_CONTINUATION}"


def normalize_wav(audio: bytes) -> bytes:
    # eSpeak writes an open-ended data size to stdout. Rebuild a finite WAV for Chrome.
    if len(audio) > MAX_WAV_BYTES:
        raise PlaybackError
    try:
        with wave.open(io.BytesIO(audio)) as source:
            if source.getnchannels() != 1 or source.getsampwidth() != 2:
                raise PlaybackError
            rate = source.getframerate()
            pcm = source.readframes(MAX_WAV_BYTES // 2)
        if not pcm or len(pcm) % 2:
            raise PlaybackError
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as target:
            target.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            target.writeframes(pcm)
        return buffer.getvalue()
    except (EOFError, wave.Error) as exc:
        raise PlaybackError from exc


async def synthesize(text: str) -> bytes:
    try:
        process = await asyncio.create_subprocess_exec(
            "espeak-ng",
            "--stdout",
            "--stdin",
            "-v",
            "en-us",
            "-s",
            "175",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env={"LC_ALL": "C.UTF-8"},
        )
    except OSError as exc:
        raise PlaybackError from exc

    try:
        async with asyncio.timeout(3):
            audio, _ = await process.communicate(text.encode("utf-8"))
        if process.returncode != 0:
            raise PlaybackError
        return normalize_wav(audio)
    except TimeoutError as exc:
        raise PlaybackError from exc
    finally:
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
            await process.communicate()
