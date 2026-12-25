import { createReadStream, createWriteStream, mkdirSync, readFileSync, statSync } from "node:fs";
import { rm } from "node:fs/promises";
import http, { type IncomingMessage, type ServerResponse } from "node:http";
import path from "node:path";
import { Transform } from "node:stream";
import { pipeline } from "node:stream/promises";
import { FamilyAgent } from "./agent.ts";
import { ClaudeBrain, DemoBrain, type Brain } from "./brain.ts";
import { Directory, FamilyStore, newId, type Task } from "./store.ts";

const MAX_UPLOAD = 1024 ** 3;
const PAGE = readFileSync(new URL("../public/index.html", import.meta.url));
class HttpError extends Error { status: number; constructor(status: number, message: string) { super(message); this.status = status; } }

export function createApp(root: string, brain: Brain, demo: boolean) {
  const directory = new Directory(root);
  const uploads = path.join(root, "uploads");
  mkdirSync(uploads, { recursive: true, mode: 0o700 });
  const agents = new Map<string, FamilyAgent>();
  const streams = new Map<string, Set<ServerResponse>>();
  const notify = (memberId: string) => streams.get(memberId)?.forEach((r) => r.write("data: changed\n\n"));

  const agentFor = (familyId: string) => {
    let agent = agents.get(familyId);
    if (!agent) agents.set(familyId, agent = new FamilyAgent(new FamilyStore(root, familyId), brain, notify));
    return agent;
  };

  async function readJson(req: IncomingMessage): Promise<any> {
    if (!req.headers["content-type"]?.startsWith("application/json")) throw new HttpError(415, "Send JSON");
    const chunks: Buffer[] = [];
    let size = 0;
    for await (const c of req) { size += c.length; if (size > 50_000) throw new HttpError(413, "Too long"); chunks.push(c); }
    try { return JSON.parse(Buffer.concat(chunks).toString()); } catch { throw new HttpError(400, "Bad JSON"); }
  }
  const json = (res: ServerResponse, body: unknown, status = 200) => {
    res.writeHead(status, { "content-type": "application/json", "cache-control": "no-store" }).end(JSON.stringify(body));
  };
  const cookie = (req: IncomingMessage) => /(?:^|;\s*)family=([\w-]+)/.exec(req.headers.cookie ?? "")?.[1] ?? "";

  async function handle(req: IncomingMessage, res: ServerResponse) {
    res.setHeader("x-content-type-options", "nosniff");
    res.setHeader("referrer-policy", "no-referrer");
    const match = /^\/m\/([\w-]+)\/(.*)$/.exec(new URL(req.url ?? "/", "http://x").pathname);
    if (!match) throw new HttpError(404, "Open the private link you were given.");
    const [, memberId, route] = match;
    if (route === "" && req.method === "GET") {
      res.setHeader("content-security-policy", "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'");
      return void res.writeHead(200, { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" }).end(PAGE);
    }
    if (route === "session" && req.method === "POST") {
      const { token } = await readJson(req);
      if (typeof token !== "string" || !directory.resolve(token, memberId)) throw new HttpError(401, "This link isn't valid.");
      const secure = process.env.BASE_URL?.startsWith("https:") ? "; Secure" : "";
      res.setHeader("set-cookie", `family=${token}; Path=/m/${memberId}/; HttpOnly; SameSite=Strict; Max-Age=31536000${secure}`);
      return json(res, { ok: true });
    }

    // Everything below needs a valid link, which also decides the family.
    const familyId = directory.resolve(cookie(req), memberId);
    if (!familyId) throw new HttpError(401, "Open the private link you were given.");
    const agent = agentFor(familyId);
    const { store } = agent;
    const visible = (t: Task | null): t is Task => Boolean(t && (t.published || t.relative_id === memberId));
    const summary = (t: Task) => ({ id: t.id, title: t.guide!.title, dish: t.dish, by: store.member(t.relative_id)!.name, summary: t.guide!.summary, video: Boolean(t.video) });

    if (route === "state" && req.method === "GET") {
      const task = agent.active(memberId);
      return json(res, {
        demo, family: store.family(), me: store.member(memberId), people: store.members().map(({ name, relation }) => ({ name, relation })),
        upload: agent.canUpload(memberId) ? task!.dish : null, busy: task?.state === "studying",
        messages: store.messages(memberId).map((m) => ({ id: m.id, sender: m.sender, text: m.text, at: m.at, card: m.card ? m.task_id : null })),
        recipes: store.tasks().filter((t) => t.published && t.guide).map(summary),
      });
    }
    if (route === "events" && req.method === "GET") {
      res.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-store" }).write("data: hello\n\n");
      const set = streams.get(memberId) ?? new Set();
      streams.set(memberId, set.add(res));
      const beat = setInterval(() => res.write(": beat\n\n"), 25_000);
      res.on("close", () => { clearInterval(beat); set.delete(res); });
      return;
    }
    if (route === "messages" && req.method === "POST") {
      const { text } = await readJson(req);
      if (typeof text !== "string" || !text.trim() || text.length > 4000) throw new HttpError(400, "Write a message of up to 4,000 characters.");
      void agent.receive(memberId, text.trim());
      return json(res, { ok: true }, 202);
    }
    if (route === "video" && req.method === "PUT") {
      if (!req.headers["content-type"]?.startsWith("video/")) throw new HttpError(415, "Choose a video file.");
      if (!agent.canUpload(memberId)) throw new HttpError(409, "Nobody is waiting for a video from you right now.");
      if (Number(req.headers["content-length"] ?? 0) > MAX_UPLOAD) throw new HttpError(413, "That video is over 1 GB.");
      const file = path.join(uploads, newId());
      let size = 0;
      const limit = new Transform({ transform(chunk, _e, done) { size += chunk.length; done(size > MAX_UPLOAD ? new HttpError(413, "That video is over 1 GB.") : null, chunk); } });
      try { await pipeline(req, limit, createWriteStream(file, { mode: 0o600 })); }
      catch (error) { await rm(file, { force: true }); throw error; }
      void agent.receiveVideo(memberId, file);
      return json(res, { ok: true }, 202);
    }
    const recipe = /^recipes\/(\d+)(\/video)?$/.exec(route);
    if (recipe) {
      const task = store.task(Number(recipe[1]));
      if (!visible(task)) throw new HttpError(404, "That recipe isn't here.");
      if (recipe[2] && req.method === "GET") {
        if (!task.video) throw new HttpError(404, "This recipe has no video.");
        return sendVideo(req, res, path.join(store.media, task.video));
      }
      if (!recipe[2] && req.method === "GET") {
        if (!task.guide) throw new HttpError(404, "That recipe isn't ready yet.");
        return json(res, { ...summary(task), guide: task.guide, words: task.words, mine: task.relative_id === memberId,
          answers: store.questions(task.id).filter((q) => q.answer !== null).map((q) => ({ question: q.text, answer: q.answer })), history: store.versions(task.id) });
      }
      if (!recipe[2] && req.method === "DELETE") {
        if (!(await agent.remove(memberId, task.id))) throw new HttpError(403, "Only the person who taught this recipe can delete it.");
        return json(res, { ok: true });
      }
    }
    throw new HttpError(404, "Not found");
  }

  const server = http.createServer((req, res) => {
    handle(req, res).catch((error) => {
      const status = error instanceof HttpError ? error.status : 500;
      if (status === 500) console.error(error);
      if (res.headersSent) return res.destroy();
      json(res, { error: status === 500 ? "Something went wrong." : error.message }, status);
    });
  });
  server.requestTimeout = 60 * 60_000; // long uploads on slow phones
  const all = () => directory.families().map(agentFor);
  return { server, agents: all, tick: () => Promise.all(all().map((a) => a.tick())), resume: () => Promise.all(all().map((a) => a.resume())) };
}

function sendVideo(req: IncomingMessage, res: ServerResponse, file: string) {
  const { size } = statSync(file);
  const range = /^bytes=(\d*)-(\d*)$/.exec(req.headers.range ?? "");
  let start = 0, end = size - 1;
  if (range && (range[1] || range[2])) {
    if (range[1]) { start = Number(range[1]); if (range[2]) end = Math.min(end, Number(range[2])); }
    else start = Math.max(0, size - Number(range[2]));
    if (start > end) return void res.writeHead(416, { "content-range": `bytes */${size}` }).end();
  }
  res.writeHead(range ? 206 : 200, { "content-type": "video/mp4", "accept-ranges": "bytes", "content-length": end - start + 1, "cache-control": "private, no-store",
    ...(range ? { "content-range": `bytes ${start}-${end}/${size}` } : {}) });
  const stream = createReadStream(file, { start, end });
  stream.on("error", () => res.destroy());
  res.on("close", () => stream.destroy());
  stream.pipe(res);
}

if (import.meta.main) {
  const demo = process.env.BRAIN === "demo";
  const app = createApp(process.env.DATA_DIR ?? path.resolve("data"), demo ? new DemoBrain() : new ClaudeBrain(), demo);
  const host = process.env.HOST ?? "127.0.0.1";
  const port = Number(process.env.PORT ?? 4300);
  app.server.listen(port, host, () => console.log(`Family agent running on http://${host}:${port}${demo ? " (demo: scripted replies)" : ""}. Open a member's private link.`));
  void app.resume();
  setInterval(() => void app.tick(), 10 * 60_000);
}
