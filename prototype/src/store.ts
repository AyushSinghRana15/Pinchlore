// Storage. Every family gets its own folder, database file and media directory.
// A FamilyStore can only reach the family it was opened for.
import { DatabaseSync } from "node:sqlite";
import { createHash, randomBytes } from "node:crypto";
import { mkdirSync, rmSync } from "node:fs";
import path from "node:path";
import type { Guide } from "./brain.ts";

export type Member = { id: string; name: string; relation: string; language: string };
export type TaskState = "queued" | "waiting_video" | "studying" | "asking" | "done" | "declined";
export type Task = {
  id: number; dish: string; relative_id: string; state: TaskState;
  video: string | null; duration: number | null; words: string;
  guide: Guide | null; prompted_at: number; nudged: number;
  /** 1 once finished: the whole family can then see it, even while a follow-up is open. */
  published: number;
};
export type Question = { id: number; task_id: number; text: string; asked_by: string | null; answer: string | null; sent: number };
export type Message = { id: number; member_id: string; sender: "agent" | "member"; text: string; task_id: number | null; card: number; at: number };

export const newId = (bytes = 9) => randomBytes(bytes).toString("base64url");
const hash = (token: string) => createHash("sha256").update(token).digest("hex");

/** Maps private links to a family and member. Holds no recipes, chats or videos. */
export class Directory {
  private db: DatabaseSync;
  readonly root: string;
  constructor(root: string) {
    this.root = root;
    mkdirSync(root, { recursive: true, mode: 0o700 });
    this.db = new DatabaseSync(path.join(root, "directory.db"));
    this.db.exec(`PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000;
      CREATE TABLE IF NOT EXISTS links(token_hash TEXT PRIMARY KEY, family_id TEXT NOT NULL, member_id TEXT NOT NULL UNIQUE)`);
  }
  addLink(familyId: string, memberId: string): string {
    const token = newId(32);
    this.db.prepare("INSERT INTO links VALUES(?,?,?)").run(hash(token), familyId, memberId);
    return token;
  }
  resolve(token: string, memberId: string): string | null {
    const row = this.db.prepare("SELECT family_id FROM links WHERE token_hash=? AND member_id=?").get(hash(token), memberId);
    return row ? String(row.family_id) : null;
  }
  families(): string[] {
    return this.db.prepare("SELECT DISTINCT family_id FROM links").all().map((r) => String(r.family_id));
  }
  close() { this.db.close(); }
}

export class FamilyStore {
  private db: DatabaseSync;
  readonly media: string;
  constructor(root: string, familyId: string) {
    if (!/^[\w-]+$/.test(familyId)) throw new Error("bad family id");
    const dir = path.join(root, "families", familyId);
    this.media = path.join(dir, "media");
    mkdirSync(this.media, { recursive: true, mode: 0o700 });
    this.db = new DatabaseSync(path.join(dir, "family.db"));
    this.db.exec(`PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON; PRAGMA busy_timeout=5000;
      CREATE TABLE IF NOT EXISTS family(name TEXT NOT NULL, agent TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS members(id TEXT PRIMARY KEY, name TEXT NOT NULL, relation TEXT NOT NULL, language TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS tasks(
        id INTEGER PRIMARY KEY, dish TEXT NOT NULL, relative_id TEXT NOT NULL REFERENCES members(id), state TEXT NOT NULL,
        video TEXT, duration REAL, words TEXT NOT NULL DEFAULT '', guide TEXT, prompted_at INTEGER NOT NULL DEFAULT 0, nudged INTEGER NOT NULL DEFAULT 0, published INTEGER NOT NULL DEFAULT 0);
      CREATE TABLE IF NOT EXISTS askers(task_id INTEGER REFERENCES tasks(id) ON DELETE CASCADE, member_id TEXT, PRIMARY KEY(task_id, member_id));
      CREATE TABLE IF NOT EXISTS questions(
        id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE, text TEXT NOT NULL,
        asked_by TEXT, answer TEXT, sent INTEGER NOT NULL DEFAULT 0);
      CREATE TABLE IF NOT EXISTS versions(
        id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES tasks(id) ON DELETE CASCADE, guide TEXT NOT NULL, reason TEXT NOT NULL, at INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS messages(
        id INTEGER PRIMARY KEY AUTOINCREMENT, member_id TEXT NOT NULL REFERENCES members(id), sender TEXT NOT NULL, text TEXT NOT NULL,
        task_id INTEGER REFERENCES tasks(id) ON DELETE CASCADE, card INTEGER NOT NULL DEFAULT 0, at INTEGER NOT NULL)`);
  }
  close() { this.db.close(); }

  setFamily(name: string, agent: string) { this.db.prepare("INSERT INTO family VALUES(?,?)").run(name, agent); }
  family() { return this.db.prepare("SELECT * FROM family").get() as { name: string; agent: string }; }
  addMember(m: Member) { this.db.prepare("INSERT INTO members VALUES(?,?,?,?)").run(m.id, m.name, m.relation, m.language); }
  members() { return this.db.prepare("SELECT * FROM members ORDER BY rowid").all() as Member[]; }
  member(id: string) { return this.members().find((m) => m.id === id) ?? null; }

  private toTask(row: any): Task { return { ...row, guide: row.guide ? JSON.parse(row.guide) : null }; }
  tasks(): Task[] { return this.db.prepare("SELECT * FROM tasks ORDER BY id").all().map((r) => this.toTask(r)); }
  task(id: number): Task | null {
    const row = this.db.prepare("SELECT * FROM tasks WHERE id=?").get(id);
    return row ? this.toTask(row) : null;
  }
  addTask(dish: string, relativeId: string): number {
    return Number(this.db.prepare("INSERT INTO tasks(dish,relative_id,state) VALUES(?,?,'queued')").run(dish, relativeId).lastInsertRowid);
  }
  setState(id: number, state: TaskState) { this.db.prepare("UPDATE tasks SET state=? WHERE id=?").run(state, id); }
  finish(id: number) { this.db.prepare("UPDATE tasks SET state='done', published=1 WHERE id=?").run(id); }
  prompted(id: number, nudged: boolean) { this.db.prepare("UPDATE tasks SET prompted_at=?, nudged=? WHERE id=?").run(Date.now(), nudged ? 1 : 0, id); }
  setVideo(id: number, file: string, duration: number, words: string) {
    this.db.prepare("UPDATE tasks SET video=?, duration=?, words=trim(words||char(10)||?) WHERE id=?").run(file, duration, words, id);
  }
  addWords(id: number, words: string) { this.db.prepare("UPDATE tasks SET words=trim(words||char(10)||?) WHERE id=?").run(words, id); }
  /** Saves the current recipe and keeps the previous versions. */
  saveGuide(id: number, guide: Guide, reason: string) {
    const json = JSON.stringify(guide);
    this.db.prepare("UPDATE tasks SET guide=? WHERE id=?").run(json, id);
    this.db.prepare("INSERT INTO versions(task_id,guide,reason,at) VALUES(?,?,?,?)").run(id, json, reason, Date.now());
  }
  versions(id: number) { return this.db.prepare("SELECT reason, at FROM versions WHERE task_id=? ORDER BY id").all(id) as { reason: string; at: number }[]; }
  /** Removes the recipe, its video, questions, history and related chat messages. */
  deleteTask(id: number) {
    const task = this.task(id);
    this.db.prepare("DELETE FROM tasks WHERE id=?").run(id);
    if (task?.video) rmSync(path.join(this.media, task.video), { force: true });
  }

  addAsker(taskId: number, memberId: string) { this.db.prepare("INSERT OR IGNORE INTO askers VALUES(?,?)").run(taskId, memberId); }
  askers(taskId: number) { return this.db.prepare("SELECT member_id FROM askers WHERE task_id=?").all(taskId).map((r) => String(r.member_id)); }

  addQuestion(taskId: number, text: string, askedBy: string | null, sent: boolean) {
    this.db.prepare("INSERT INTO questions(task_id,text,asked_by,sent) VALUES(?,?,?,?)").run(taskId, text, askedBy, sent ? 1 : 0);
  }
  questions(taskId: number) { return this.db.prepare("SELECT * FROM questions WHERE task_id=? ORDER BY id").all(taskId) as Question[]; }
  waitingQuestions() { return this.db.prepare("SELECT * FROM questions WHERE sent=0 ORDER BY id").all() as Question[]; }
  markSent(id: number) { this.db.prepare("UPDATE questions SET sent=1 WHERE id=?").run(id); }
  answer(id: number, text: string) { this.db.prepare("UPDATE questions SET answer=? WHERE id=?").run(text, id); }

  addMessage(memberId: string, sender: "agent" | "member", text: string, taskId: number | null = null, card = false) {
    this.db.prepare("INSERT INTO messages(member_id,sender,text,task_id,card,at) VALUES(?,?,?,?,?,?)").run(memberId, sender, text, taskId, card ? 1 : 0, Date.now());
  }
  messages(memberId: string) { return this.db.prepare("SELECT * FROM messages WHERE member_id=? ORDER BY id").all(memberId) as Message[]; }
}

export function createFamily(root: string, name: string, agent: string, people: Omit<Member, "id">[]) {
  const directory = new Directory(root);
  const familyId = newId();
  const store = new FamilyStore(root, familyId);
  store.setFamily(name, agent);
  const links = people.map((p) => {
    const id = newId();
    store.addMember({ id, ...p });
    store.addMessage(id, "agent", `Hi ${p.name}, I'm ${agent}, the ${name} family's AI helper. Ask me for a family dish and I'll get it from whoever makes it best. Everything you teach me stays in this family's recipe library.`);
    return { ...p, id, token: directory.addLink(familyId, id) };
  });
  store.close();
  directory.close();
  return { familyId, links };
}
