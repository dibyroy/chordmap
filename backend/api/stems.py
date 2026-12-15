"""Serve synchronized mono audio from the existing four-channel stem cache."""

import re
import struct

import numpy as np
import soundfile as sf
from fastapi import HTTPException
from fastapi.responses import StreamingResponse

from studio.audio import SR
from studio.waves import STEMS


def bounds(header, length):
    """Return a half-open byte interval, supporting suffix and open ranges."""
    if not header:
        return 0, length
    match = re.fullmatch(r"bytes=(\d{0,15})-(\d{0,15})", header.strip())
    if match:
        start, end = match.groups()
        if not start and end and int(end):
            return max(0, length - int(end)), length
        if start:
            left = int(start)
            right = min(length, int(end) + 1) if end else length
            if left < right:
                return left, right
    raise HTTPException(416, "Invalid audio range", headers={"Content-Range": f"bytes */{length}"})


def blocks(path, track, header, start, end):
    if start < len(header):
        yield header[start:end]
    if end <= len(header):
        return
    offset = max(0, start - len(header))
    remaining = end - len(header) - offset
    with sf.SoundFile(path) as source:
        source.seek(offset // 2)
        skip = offset % 2
        while remaining:
            channels = source.read(min(32768, (remaining + skip + 1) // 2), dtype="float32")
            if not len(channels):
                break
            if track == "instrumental":
                samples = channels[:, :3].sum(axis=1)
            else:
                samples = channels[:, STEMS.index(track)]
            raw = np.rint(np.clip(samples, -1, 1) * 32767).astype("<i2").tobytes()
            data = raw[skip : skip + remaining]
            yield data
            remaining -= len(data)
            skip = 0


def stream(path, track, byte_range):
    if track not in (*STEMS, "instrumental") or not path.is_file():
        raise HTTPException(404, "Stem unavailable. Reanalyze this recording.")
    try:
        info = sf.info(path)
    except (OSError, RuntimeError):
        raise HTTPException(409, "Cannot read the saved stems. Reanalyze this recording.")
    if info.channels != 4 or info.samplerate != SR:
        raise HTTPException(409, "Incompatible stem cache.")
    size = info.frames * 2
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", 36 + size, b"WAVE", b"fmt ", 16, 1, 1, SR, SR * 2, 2, 16, b"data", size,
    )
    length = len(header) + size
    start, end = bounds(byte_range, length)
    headers = {"Accept-Ranges": "bytes", "Content-Length": str(end - start), "Cache-Control": "private, no-store"}
    if byte_range:
        headers["Content-Range"] = f"bytes {start}-{end - 1}/{length}"
    return StreamingResponse(
        blocks(path, track, header, start, end),
        status_code=206 if byte_range else 200,
        media_type="audio/wav",
        headers=headers,
    )
