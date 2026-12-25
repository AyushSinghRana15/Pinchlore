import { execFile } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { promisify } from "node:util";

const run = promisify(execFile);
const opts = { maxBuffer: 20_000_000, timeout: 30 * 60_000 };
export const MAX_MINUTES = 20;
export class VideoError extends Error {}

/** Checks the upload, then makes a phone-friendly copy without location or other metadata. */
export async function prepareVideo(input: string, output: string): Promise<number> {
  let info: any;
  try {
    const { stdout } = await run("ffprobe", ["-v", "error", "-protocol_whitelist", "file", "-show_entries", "format=duration:stream=codec_type", "-of", "json", input], opts);
    info = JSON.parse(stdout);
  } catch { throw new VideoError("I couldn't open that file as a video."); }
  const duration = Number(info.format?.duration);
  if (!info.streams?.some((s: any) => s.codec_type === "video") || !(duration > 0)) throw new VideoError("I couldn't open that file as a video.");
  if (duration > MAX_MINUTES * 60) throw new VideoError(`That video is over ${MAX_MINUTES} minutes. Could you send a shorter one?`);
  await run("ffmpeg", ["-v", "error", "-y", "-protocol_whitelist", "file", "-i", input, "-map", "0:v:0", "-map", "0:a:0?", "-map_metadata", "-1", "-map_chapters", "-1",
    "-vf", "scale=w='min(1280,iw)':h='min(1280,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2,format=yuv420p",
    "-c:v", "libx264", "-preset", "veryfast", "-crf", "25", "-c:a", "aac", "-movflags", "+faststart", output], opts);
  return duration;
}

export async function sampleFrames(file: string, duration: number, count = 24) {
  const dir = await mkdtemp(path.join(tmpdir(), "frames-"));
  try {
    const n = Math.max(1, Math.min(count, Math.floor(duration)));
    const frames: { seconds: number; jpeg: Buffer }[] = [];
    for (let i = 0; i < n; i++) {
      const seconds = Math.round(((i + 0.5) * duration / n) * 10) / 10;
      const out = path.join(dir, `${i}.jpg`);
      await run("ffmpeg", ["-v", "error", "-ss", String(seconds), "-i", file, "-frames:v", "1", "-vf", "scale=768:768:force_original_aspect_ratio=decrease", "-q:v", "4", out], opts);
      frames.push({ seconds, jpeg: await readFile(out) });
    }
    return frames;
  } finally { await rm(dir, { recursive: true, force: true }); }
}

/** Optional speech to text: TRANSCRIBE_CMD is a program that takes a WAV path and prints the words. */
export async function transcribe(file: string): Promise<string> {
  const command = process.env.TRANSCRIBE_CMD;
  if (!command) return "";
  const dir = await mkdtemp(path.join(tmpdir(), "audio-"));
  try {
    const wav = path.join(dir, "audio.wav");
    await run("ffmpeg", ["-v", "error", "-i", file, "-map", "0:a:0?", "-ac", "1", "-ar", "16000", wav], opts);
    return (await run(command, [wav], opts)).stdout.trim();
  } catch (error) {
    console.error("Transcription failed:", error instanceof Error ? error.message : error);
    return "";
  } finally { await rm(dir, { recursive: true, force: true }); }
}
