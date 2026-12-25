import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import type { AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import path from "node:path";
import { after, before, test } from "node:test";
import { numbersToCheck } from "../src/agent.ts";
import { DemoBrain, type StudyInput } from "../src/brain.ts";
import { createApp } from "../src/server.ts";
import { createFamily } from "../src/store.ts";

class FlakyBrain extends DemoBrain {
  fail = false;
  async study(input: StudyInput) { if (this.fail) throw new Error("offline"); return super.study(input); }
}
const root = mkdtempSync(path.join(tmpdir(), "family-test-"));
const brain = new FlakyBrain();
const people = [
  { name: "Asha", relation: "Grandmother", language: "English" },
  { name: "Ravi", relation: "Grandson", language: "English" },
  { name: "Meena", relation: "Aunt", language: "English" },
];
const one = createFamily(root, "One", "Pip", people);
const two = createFamily(root, "Two", "Pip", people);
const [asha, ravi, meena] = one.links;
const outsider = two.links[1];
const app = createApp(root, brain, true);
let origin = "";
const clip = path.join(root, "clip.mov");

type Person = { id: string; token: string };
const call = (p: Person, route: string, init: RequestInit = {}, token = p.token) =>
  fetch(`${origin}/m/${p.id}/${route}`, { ...init, headers: { cookie: `family=${token}`, ...init.headers } });
const settle = async () => { for (const a of app.agents()) await a.idle(); };
const state = async (p: Person) => (await call(p, "state")).json() as Promise<any>;
const say = async (p: Person, text: string) => {
  const r = await call(p, "messages", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ text }) });
  assert.equal(r.status, 202); await settle();
};
const upload = async (p: Person, body: Buffer = readFileSync(clip)) => {
  const r = await call(p, "video", { method: "PUT", headers: { "content-type": "video/quicktime" }, body: new Uint8Array(body) });
  await settle(); return r.status;
};
const last = async (p: Person) => (await state(p)).messages.at(-1);

before(async () => {
  execFileSync("ffmpeg", ["-v", "error", "-f", "lavfi", "-i", "testsrc=d=3:s=320x240:r=10", "-f", "lavfi", "-i", "sine=d=3", "-metadata", "location=+12.9+77.6/", "-pix_fmt", "yuv420p", clip]);
  await new Promise<void>((r) => app.server.listen(0, "127.0.0.1", r));
  origin = `http://127.0.0.1:${(app.server.address() as AddressInfo).port}`;
});
after(() => { app.server.closeAllConnections(); app.server.close(); rmSync(root, { recursive: true, force: true }); });

test("a request becomes a saved recipe with its cooking process", async () => {
  assert.equal(await upload(asha), 409, "no video accepted before anyone asks");
  await say(ravi, "I want to learn Asha's dal recipe");
  assert.match((await last(asha)).text, /Ravi would love to learn your dal/);
  assert.equal((await state(asha)).upload, "dal");

  assert.equal(await upload(asha, Buffer.from("not a video")), 202);
  assert.match((await last(asha)).text, /couldn't open that file/);
  assert.equal(await upload(asha), 202);
  assert.match((await last(asha)).text, /How much/);
  assert.equal((await call(ravi, "recipes/1")).status, 404, "unfinished recipe is private");
  assert.equal((await call(ravi, "recipes/1/video")).status, 404, "unfinished video is private");

  await say(asha, "A small steel cup");
  assert.match((await last(asha)).text, /How can you tell/, "asks one question at a time");
  await say(asha, "When it stops foaming");

  const got = await last(ravi);
  assert.equal(got.card, 1);
  const recipe = await (await call(ravi, "recipes/1")).json() as any;
  assert.equal(recipe.guide.steps[0].done_when, "When it stops foaming");
  assert.equal(recipe.answers.length, 2);
  assert.equal(recipe.history.length, 3);
  const video = await call(ravi, "recipes/1/video", { headers: { range: "bytes=0-99" } });
  assert.equal(video.status, 206);
  assert.equal((await video.arrayBuffer()).byteLength, 100);
  assert.deepEqual(readdirSync(path.join(root, "uploads")), [], "original upload is removed");
  const media = path.join(root, "families", one.familyId, "media");
  assert.doesNotMatch(execFileSync("ffprobe", ["-v", "error", "-show_entries", "format_tags", path.join(media, readdirSync(media)[0])]).toString(), /12\.9/, "location is stripped");
});

test("a saved recipe is reused without asking the relative again", async () => {
  const before = (await state(asha)).messages.length;
  await say(meena, "Can I get Asha's dal recipe?");
  assert.equal((await last(meena)).card, 1);
  assert.equal((await state(asha)).messages.length, before);
});

test("a gap is passed to the relative and the answer is saved for everyone", async () => {
  await say(meena, "What if the dal is too thick?");
  assert.match((await last(asha)).text, /Meena asks: What if the dal is too thick/);
  assert.equal((await state(ravi)).recipes.length, 1, "recipe stays available during a follow-up");
  await say(asha, "Add hot water, never cold");
  assert.match((await last(meena)).text, /hot water, never cold/);
  const messages = (await state(asha)).messages.length;
  await say(ravi, "What if the dal is too thick?");
  assert.match((await last(ravi)).text, /hot water/);
  assert.equal((await state(asha)).messages.length, messages);
});

test("one family can never reach another", async () => {
  assert.equal((await state(outsider)).recipes.length, 0);
  assert.equal((await call(outsider, "recipes/1")).status, 404);
  assert.equal((await call(ravi, "state", {}, outsider.token)).status, 401);
  assert.equal((await call(ravi, "state", {}, asha.token)).status, 401, "a link only works for its own person");
  assert.equal((await call(ravi, "recipes/1/video", {}, "wrong")).status, 401);
  await say(outsider, "I want Asha's dal recipe");
  assert.match((await last(two.links[0])).text, /Ravi would love/, "goes to their own Asha");
  assert.equal((await state(asha)).messages.some((m: any) => /queued/.test(m.text)), false);
  assert.equal((await state(asha)).upload, null);
});

test("requests queue, and a relative can say no", async () => {
  await say(ravi, "Asha's kheer recipe");
  await say(meena, "Asha's pickle recipe");
  assert.equal((await state(asha)).upload, "kheer");
  await say(asha, "no thanks");
  assert.match((await last(ravi)).text, /would rather not share kheer/);
  assert.equal((await state(asha)).upload, "pickle");
});

test("a failed study keeps the video and can be retried", async () => {
  brain.fail = true;
  await upload(asha);
  assert.match((await last(asha)).text, /video is saved/);
  brain.fail = false;
  await say(asha, "try again");
  assert.match((await last(asha)).text, /How much/);
});

test("reminders are sent once, and not at night", async () => {
  const agent = app.agents().find((a) => a.store.member(asha.id))!;
  const count = async () => (await state(asha)).messages.length;
  const start = await count();
  const day = new Date(Date.now() + 2 * 86_400_000);
  await agent.tick(new Date(new Date(day).setHours(3)));
  assert.equal(await count(), start);
  await agent.tick(new Date(new Date(day).setHours(12)));
  await agent.tick(new Date(new Date(day).setHours(13)));
  assert.equal(await count(), start + 1);
});

test("only the teacher can delete a recipe, and its video goes too", async () => {
  const media = path.join(root, "families", one.familyId, "media");
  const file = app.agents().find((a) => a.store.member(asha.id))!.store.task(1)!.video!;
  assert.equal((await call(ravi, "recipes/1", { method: "DELETE" })).status, 403);
  assert.equal((await call(asha, "recipes/1", { method: "DELETE" })).status, 200);
  assert.equal(existsSync(path.join(media, file)), false);
  assert.equal((await call(ravi, "recipes/1")).status, 404);
});

test("numbers nobody said are flagged", () => {
  const guide = { title: "", summary: "", ingredients: [{ name: "Salt", amount: "2 tsp" }, { name: "Dal", amount: "1 cup" }], tools: [], steps: [], tips: [], not_known: [] };
  assert.deepEqual(numbersToCheck(guide, "I use 1 cup of dal"), ["Salt: 2 tsp"]);
});
