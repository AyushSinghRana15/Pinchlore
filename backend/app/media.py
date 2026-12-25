"""Recordings on disk, and the FFmpeg steps that make them safe and small.

Files live at {family}/{recording}/. Nothing here is served without a permission check in recipes.py.
"""

import asyncio
import json
import shutil
import time
from pathlib import Path
from uuid import UUID

MAX_MINUTES = 20
MAX_VOICE_MINUTES = 5
FRAMES = 24
AUDIO_PART = 600  # seconds: long enough to be cheap, short enough for the speech service
# Uploads are untrusted. Playlist formats are left out because they can point at other files on this disk.
SAFE = ["-protocol_whitelist", "file", "-format_whitelist", "mov,matroska,webm,avi,mpegts,mpeg,ogg,wav,mp3,aac,flac"]


class BadMedia(Exception):
    """The file itself is the problem. key is the wording to send, from phrases.py."""

    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key = key


class Storage:
    def __init__(self, root: str) -> None:
        self.root = Path(root)

    def folder(self, family_id: UUID, recording_id: UUID) -> Path:
        return self.root / str(family_id) / str(recording_id)

    def upload(self, family_id: UUID, recording_id: UUID) -> Path:
        return self.folder(family_id, recording_id) / "upload.part"

    def video(self, family_id: UUID, recording_id: UUID) -> Path:
        return self.folder(family_id, recording_id) / "video.mp4"

    def voice(self, family_id: UUID, recording_id: UUID) -> Path:
        return self.folder(family_id, recording_id) / "voice.m4a"

    def poster(self, family_id: UUID, recording_id: UUID) -> Path:
        return self.folder(family_id, recording_id) / "poster.jpg"

    def frames(self, family_id: UUID, recording_id: UUID) -> list[tuple[float, Path]]:
        """Stills taken from the video, in order, named by their second."""
        found = (self.folder(family_id, recording_id) / "frames").glob("*.jpg")
        return sorted((float(p.stem), p) for p in found)

    def remove(self, family_id: UUID, recording_id: UUID | None = None) -> None:
        shutil.rmtree(self.folder(family_id, recording_id) if recording_id else self.root / str(family_id), ignore_errors=True)

    def room_for(self, size: int) -> bool:
        """The original and the smaller copy exist together for a while."""
        return shutil.disk_usage(self.root).free > size * 2 + 1_000_000_000

    def sweep(self, days: int = 7) -> int:
        """Removes uploads nobody finished."""
        old = [p for p in self.root.glob("*/*/upload.part") if p.stat().st_mtime < time.time() - days * 86400]
        for p in old:
            p.unlink(missing_ok=True)
        return len(old)


async def _run(*args: str | Path, limit: float = 1800) -> bytes:
    process = await asyncio.create_subprocess_exec(
        *map(str, args), stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        out, _ = await asyncio.wait_for(process.communicate(), limit)
    except BaseException:
        if process.returncode is None:
            process.kill()
            await process.wait()
        raise
    if process.returncode:
        raise RuntimeError(f"{args[0]} exited with {process.returncode}")
    return out


async def _probe(source: Path) -> tuple[float, set[str]]:
    try:
        info = json.loads(await _run(
            "ffprobe", "-v", "error", *SAFE, "-show_entries", "format=duration:stream=codec_type", "-of", "json", source, limit=60))
        return float(info.get("format", {}).get("duration") or 0), {s.get("codec_type") for s in info.get("streams", [])}
    except (RuntimeError, ValueError):
        return 0, set()


async def prepare_video(source: Path, folder: Path) -> float:
    """Makes a phone-friendly copy without location or other metadata, plus stills. Returns its length."""
    # Recordings made in a browser often don't state their length, so it is checked again after converting.
    claimed, kinds = await _probe(source)
    if "video" not in kinds:
        raise BadMedia("bad_video")
    if claimed > MAX_MINUTES * 60 + 1:
        raise BadMedia("long_video")
    video, draft = folder / "video.mp4", folder / "draft.mp4"
    size = "scale=w='min(1280,iw)':h='min(1280,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,format=yuv420p"
    try:
        await _run(
            "ffmpeg", "-v", "error", "-y", *SAFE, "-i", source, "-map", "0:v:0", "-map", "0:a:0?", "-map_metadata", "-1",
            "-map_chapters", "-1", "-t", str(MAX_MINUTES * 60), "-vf", size, "-c:v", "libx264", "-preset", "veryfast", "-crf", "26",
            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", draft)
    except RuntimeError:
        raise BadMedia("bad_video") from None
    seconds, _ = await _probe(draft)
    if seconds <= 0:
        raise BadMedia("bad_video")
    stills = folder / "frames"
    shutil.rmtree(stills, ignore_errors=True)
    stills.mkdir()
    count = max(1, min(FRAMES, int(seconds)))
    for i in range(count):
        at = round((i + 0.5) * seconds / count, 1)
        await _run("ffmpeg", "-v", "error", "-y", "-ss", str(at), "-i", draft, "-frames:v", "1",
                   "-vf", "scale=768:768:force_original_aspect_ratio=decrease", "-q:v", "5", stills / f"{at:07.1f}.jpg")
    middle = sorted(stills.iterdir())[count // 2]
    shutil.copy(middle, folder / "poster.jpg")
    draft.rename(video)
    return seconds


async def prepare_voice(source: Path, folder: Path) -> float:
    _, kinds = await _probe(source)
    if "audio" not in kinds:
        raise BadMedia("bad_voice")
    voice = folder / "voice.m4a"
    try:
        await _run("ffmpeg", "-v", "error", "-y", *SAFE, "-i", source, "-map", "0:a:0", "-map_metadata", "-1",
                   "-t", str(MAX_VOICE_MINUTES * 60), "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", voice)
    except RuntimeError:
        raise BadMedia("bad_voice") from None
    return (await _probe(voice))[0]


async def audio_parts(source: Path, folder: Path) -> list[tuple[float, bytes]]:
    """The sound as small MP3 pieces with their starting second. Empty when there is no sound."""
    seconds, kinds = await _probe(source)
    if "audio" not in kinds:
        return []
    parts = []
    piece = folder / "audio.mp3"
    for start in range(0, max(1, int(seconds + 0.999)), AUDIO_PART):
        await _run("ffmpeg", "-v", "error", "-y", "-ss", str(start), "-t", str(AUDIO_PART), "-i", source, "-map", "0:a:0",
                   "-ac", "1", "-ar", "16000", "-b:a", "48k", piece)
        parts.append((float(start), piece.read_bytes()))
    piece.unlink(missing_ok=True)
    return parts
