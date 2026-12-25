// Draws the two short demo videos: node scripts/demo/draw.mjs  (needs Chrome and FFmpeg)
import { execFileSync } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "../../frontend/node_modules/@playwright/test/index.mjs";

const here = import.meta.dirname, S = 4; // seconds for each scene
const hand = (x, y) => `<g transform="translate(${x} ${y})"><path d="M0 0c30-14 62-10 84 8l70 10v44l-76-4C54 66 20 60 2 42z" fill="#b97a56"/><path d="M150 14h90v52h-90z" fill="#7b3f61"/></g>`;
const pan = (fill, extra = "") => `<ellipse cx="320" cy="205" rx="210" ry="74" fill="#2d2d33"/><ellipse cx="320" cy="196" rx="186" ry="58" fill="${fill}"/><path d="M520 190l110-26 6 22-112 34z" fill="#1c1c20"/>${extra}`;
const pot = (extra = "") => `<path d="M170 140h300v120a50 50 0 0 1-50 46H220a50 50 0 0 1-50-46z" fill="#a9b2b8"/><ellipse cx="320" cy="140" rx="150" ry="34" fill="#c9d0d4"/>${extra}`;
const dots = (n, color, r, x, y, w, h) => Array.from({ length: n }, (_, i) => `<circle cx="${x + (i * 97) % w}" cy="${y + (i * 53) % h}" r="${r}" fill="${color}"/>`).join("");
const onions = (color) => Array.from({ length: 34 }, (_, i) => `<path d="M${190 + (i * 71) % 250} ${166 + (i * 37) % 52}q14-12 28 0" stroke="${color}" stroke-width="7" fill="none" stroke-linecap="round"/>`).join("");
const steam = `<g stroke="#fff" stroke-width="8" stroke-linecap="round" fill="none" opacity=".8"><path d="M270 100q-16-22 0-44t0-44M320 96q-16-22 0-44t0-44M370 100q-16-22 0-44t0-44"/></g>`;

const film = (onion) => [
  pot(`<ellipse cx="320" cy="142" rx="136" ry="26" fill="#a8d4e6"/>${dots(40, "#e8a33d", 5, 205, 128, 230, 28)}${hand(330, 96)}`),
  pot(`<ellipse cx="320" cy="142" rx="136" ry="26" fill="#e8b84a"/>${dots(24, "#d98e1f", 4, 215, 130, 210, 24)}<path d="M300 118l70-62 14 14-66 62z" fill="#c0c7cc"/>${dots(8, "#f2b200", 4, 290, 120, 40, 16)}`),
  pot(`<path d="M160 134q160-60 320 0z" fill="#8f999f"/><rect x="306" y="84" width="28" height="26" rx="5" fill="#333"/>${steam}`),
  pan("#d9a441", onions("#efe3cf") + hand(400, 90)),
  pan("#c98a2c", onions(onion) + dots(14, "#4b2e12", 4, 210, 172, 220, 46)),
  `<ellipse cx="320" cy="230" rx="190" ry="62" fill="#f7f3ea"/><ellipse cx="320" cy="216" rx="160" ry="46" fill="#e3a92f"/>${onions(onion).replaceAll("190", "240")}${dots(9, "#3f8f4a", 6, 240, 200, 160, 30)}`,
];

const browser = await chromium.launch({ channel: "chrome" });
const page = await browser.newPage({ viewport: { width: 640, height: 360 }, deviceScaleFactor: 2 });
for (const [name, onion] of [["asha", "#7a3b10"], ["ravi", "#f0dfb8"]]) {
  const folder = mkdtempSync(join(tmpdir(), "pinchlore-")), scenes = film(onion);
  for (const [i, scene] of scenes.entries()) {
    await page.setContent(`<body style="margin:0"><svg width="640" height="360" viewBox="0 0 640 360"><rect width="640" height="360" fill="${name === "asha" ? "#d8c3a5" : "#c9d3c0"}"/><rect y="250" width="640" height="110" fill="${name === "asha" ? "#8a5a3c" : "#6f7f86"}"/>${scene}</svg>`);
    await page.screenshot({ path: join(folder, `${i}.png`) });
  }
  const inputs = scenes.flatMap((_, i) => ["-loop", "1", "-t", String(S), "-i", join(folder, `${i}.png`)]);
  const zoom = scenes.map((_, i) => `[${i}:v]zoompan=z='1+0.0006*on':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=960x540:fps=25[v${i}]`).join(";");
  execFileSync("ffmpeg", ["-v", "error", "-y", ...inputs, "-filter_complex", `${zoom};${scenes.map((_, i) => `[v${i}]`).join("")}concat=n=${scenes.length}[v]`,
    "-map", "[v]", "-c:v", "libx264", "-crf", "30", "-pix_fmt", "yuv420p", "-movflags", "+faststart", join(here, `${name}.mp4`)]);
}
await browser.close();
