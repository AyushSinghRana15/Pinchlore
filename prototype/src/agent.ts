// One agent per family. It is given only that family's storage, and code (not the AI)
// decides who gets messaged and what is shared.
import path from "node:path";
import { explainError, type Brain, type Guide } from "./brain.ts";
import type { FamilyStore, Member, Task } from "./store.ts";
import { newId } from "./store.ts";
import { prepareVideo, sampleFrames, transcribe, VideoError } from "./video.ts";
import { rm } from "node:fs/promises";

const MAX_QUESTIONS = 5;
const DAY = 24 * 60 * 60_000;
const ACTIVE = ["waiting_video", "studying", "asking"];
const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase();

export class FamilyAgent {
  private queue: Promise<unknown> = Promise.resolve();
  readonly store: FamilyStore;
  private brain: Brain;
  private changed: (memberId: string) => void;
  constructor(store: FamilyStore, brain: Brain, changed: (memberId: string) => void = () => {}) {
    this.store = store; this.brain = brain; this.changed = changed;
  }

  /** One thing at a time per family, so two messages can't act on the same recipe at once. */
  private enqueue<T>(work: () => Promise<T>): Promise<T> {
    const next = this.queue.then(work);
    this.queue = next.catch(() => {});
    return next;
  }
  idle() { return this.queue; }

  active(memberId: string): Task | null {
    return this.store.tasks().find((t) => t.relative_id === memberId && ACTIVE.includes(t.state)) ?? null;
  }
  private openQuestion(task: Task) { return this.store.questions(task.id).find((q) => q.sent && q.answer === null) ?? null; }

  private post(memberId: string, text: string, taskId: number | null = null, card = false) {
    this.store.addMessage(memberId, "agent", text, taskId, card);
    this.changed(memberId);
  }
  /** For fixed wording: put it in the reader's language, or send it as written if that fails. */
  private async say(member: Member, text: string, taskId: number | null = null, card = false) {
    let out = text;
    try { out = await this.brain.phrase(text, member); } catch (e) { console.error("Phrasing failed:", explainError(e)); }
    this.post(member.id, out, taskId, card);
  }

  receive(memberId: string, text: string): Promise<void> {
    const task = this.active(memberId);
    this.store.addMessage(memberId, "member", text, task?.id ?? null);
    this.changed(memberId);
    return this.enqueue(async () => {
      const member = this.store.member(memberId)!;
      try { await this.handle(member, text); }
      catch (error) {
        console.error("Agent error:", explainError(error));
        this.post(memberId, "Sorry, I got stuck there. Nothing is lost. Send me a message in a little while and I'll pick it up.");
      }
    });
  }

  private async handle(member: Member, text: string) {
    const task = this.active(member.id);
    if (task?.state === "studying") { // an earlier attempt failed: keep what they said and try again
      this.store.addWords(task.id, text);
      return this.study(task.id);
    }
    const question = task ? this.openQuestion(task) : null;
    const guides = this.store.tasks().filter((t) => t.guide && t.published);
    const route = await this.brain.route({
      agent: this.store.family().agent, member, members: this.store.members(), text,
      recent: this.store.messages(member.id).slice(-11, -1).map(({ sender, text }) => ({ sender, text })),
      pending: task ? { dish: task.dish, waiting_for: task.state === "waiting_video" ? "video" : "answer", question: question?.text ?? null } : null,
      guides: guides.map((g) => ({ id: g.id, dish: g.dish, relative: this.store.member(g.relative_id)!.name })),
    });
    const guide = guides.find((g) => g.id === route.guide_id);

    if (task && route.kind === "reply_to_pending") {
      if (question) this.store.answer(question.id, text); else this.store.addWords(task.id, text);
      return this.study(task.id);
    }
    if (task && route.kind === "decline_pending") return this.decline(member, task, question?.id ?? null);
    if (task && route.kind === "later") this.store.prompted(task.id, false);
    if (route.kind === "guide_question" && guide) return this.guideQuestion(member, guide, text);
    if (route.kind === "recipe_request" && route.dish) {
      if (guide) return this.say(member, `We already have this one. Here's ${guide.guide!.title}.`, guide.id, true);
      const relative = route.member_id ? this.store.member(route.member_id) : null;
      if (relative) return this.request(member, relative, route.dish);
    }
    this.post(member.id, route.reply || "Tell me a dish and who makes it, and I'll ask them.");
  }

  private async request(asker: Member, relative: Member, dish: string) {
    const open = this.store.tasks().find((t) => t.relative_id === relative.id && same(t.dish, dish) && t.state !== "declined");
    if (open?.guide && open.published) return this.say(asker, `We already have this one. Here's ${open.guide.title}.`, open.id, true);
    const id = open?.id ?? this.store.addTask(dish, relative.id);
    this.store.addAsker(id, asker.id);
    if (asker.id !== relative.id) {
      await this.say(asker, open ? `I've already asked ${relative.name} about ${dish}. I'll send it to you too.` : `Lovely choice. I'll ask ${relative.name} and send you the recipe when it's ready.`);
    }
    await this.next(relative);
  }

  /** Gives a relative their next request, but only when they have nothing else open. */
  private async next(relative: Member) {
    if (this.active(relative.id)) return;
    const question = this.store.waitingQuestions().find((q) => this.store.task(q.task_id)?.relative_id === relative.id);
    if (question) {
      this.store.markSent(question.id);
      this.store.setState(question.task_id, "asking");
      this.store.prompted(question.task_id, false);
      return this.post(relative.id, question.text, question.task_id);
    }
    const task = this.store.tasks().find((t) => t.relative_id === relative.id && t.state === "queued");
    if (!task) return;
    this.store.setState(task.id, "waiting_video");
    this.store.prompted(task.id, false);
    const names = this.store.askers(task.id).filter((id) => id !== relative.id).map((id) => this.store.member(id)!.name);
    await this.say(relative, names.length
      ? `${names.join(" and ")} would love to learn your ${task.dish}. Next time you make it, could you film it and send it to me? Just your hands and the pan is fine, and talk as you go if you like. If you'd rather not, that's fine too.`
      : `I'd love to save your ${task.dish}. Next time you make it, film it and send it to me here.`, task.id);
  }

  canUpload(memberId: string) { return this.active(memberId)?.state === "waiting_video"; }

  receiveVideo(memberId: string, upload: string): Promise<void> {
    return this.enqueue(async () => {
      const member = this.store.member(memberId)!;
      const task = this.active(memberId);
      const file = `${newId()}.mp4`;
      const saved = path.join(this.store.media, file);
      try {
        if (task?.state !== "waiting_video") return;
        this.store.addMessage(memberId, "member", "Sent a video", task.id);
        await this.say(member, "Got it, thank you. Let me watch it properly.", task.id);
        const duration = await prepareVideo(upload, saved);
        this.store.setVideo(task.id, file, duration, await transcribe(saved));
        await this.study(task.id);
      } catch (error) {
        const stored = task && this.store.task(task.id)?.video === file;
        if (!stored) await rm(saved, { force: true });
        console.error("Video error:", explainError(error));
        this.post(memberId, error instanceof VideoError ? error.message
          : stored ? "Your video is saved, but I couldn't study it just now. Send me any message in a little while and I'll try again."
          : "Something went wrong with that video. Could you send it again?");
      } finally { await rm(upload, { force: true }); }
    });
  }

  private async study(taskId: number): Promise<void> {
    this.store.setState(taskId, "studying");
    const task = this.store.task(taskId)!;
    const relative = this.store.member(task.relative_id)!;
    const questions = this.store.questions(taskId).filter((q) => q.answer !== null);
    const latest = questions.at(-1);
    const followUp = Boolean(latest?.asked_by) && task.guide !== null;
    const qa = questions.map((q) => ({ question: q.text, answer: q.answer! }));
    const askers = this.store.askers(taskId);
    const reader = this.store.member(askers.find((id) => id !== relative.id) ?? relative.id)!;
    const frames = task.video ? await sampleFrames(path.join(this.store.media, task.video), task.duration!) : [];
    const left = followUp ? 0 : Math.max(0, MAX_QUESTIONS - questions.filter((q) => !q.asked_by).length);
    const result = await this.brain.study({ dish: task.dish, relative, guideLanguage: reader.language, words: task.words, frames, qa, previous: task.guide, questionsLeft: left });

    const guide: Guide = { ...result.guide, check: numbersToCheck(result.guide, [task.words, ...qa.map((x) => x.answer)].join(" ")) };
    this.store.saveGuide(taskId, guide, latest ? `${relative.name} answered: ${latest.text}` : "First version");
    if (result.question && left > 0) {
      this.store.addQuestion(taskId, result.question, null, true);
      this.store.setState(taskId, "asking");
      this.store.prompted(taskId, false);
      return this.post(relative.id, result.question, taskId);
    }
    this.store.finish(taskId);
    if (followUp) {
      const asker = this.store.member(latest!.asked_by!)!;
      await this.say(relative, `Thank you. I've told ${asker.name} and added it to the recipe.`, taskId);
      await this.say(asker, `${relative.name} answered: "${latest!.answer}" I've added it to the recipe.`, taskId, true);
    } else {
      await this.say(relative, `That's everything, thank you. ${guide.title} is saved in the family library. Please check I got it right.`, taskId, true);
      for (const id of askers) if (id !== relative.id) await this.say(this.store.member(id)!, `${relative.name} shared it! Here's ${guide.title}.`, taskId, true);
    }
    await this.next(relative);
  }

  private async decline(member: Member, task: Task, questionId: number | null) {
    if (questionId !== null) {
      this.store.answer(questionId, "(preferred not to answer)");
      return this.study(task.id);
    }
    this.store.setState(task.id, "declined");
    await this.say(member, "Of course, no problem at all.");
    for (const id of this.store.askers(task.id)) {
      if (id !== member.id) await this.say(this.store.member(id)!, `${member.name} would rather not share ${task.dish} right now.`);
    }
    await this.next(member);
  }

  private async guideQuestion(asker: Member, task: Task, text: string) {
    const relative = this.store.member(task.relative_id)!;
    const qa = this.store.questions(task.id).filter((q) => q.answer).map((q) => ({ question: q.text, answer: q.answer! }));
    const result = await this.brain.answer({ question: text, guide: task.guide!, qa, asker, relative });
    if (result.answer) return this.post(asker.id, result.answer, task.id);
    if (asker.id === relative.id) return this.say(asker, "That isn't in the recipe yet.", task.id);
    this.store.addQuestion(task.id, result.question_for_relative, asker.id, false);
    await this.say(asker, `The recipe doesn't say, so I'll ask ${relative.name} and let you know.`, task.id);
    await this.next(relative);
  }

  /** Only the person who taught a recipe can delete it. */
  remove(memberId: string, taskId: number): Promise<boolean> {
    return this.enqueue(async () => {
      const task = this.store.task(taskId);
      if (!task || task.relative_id !== memberId) return false;
      this.store.deleteTask(taskId);
      for (const m of this.store.members()) this.changed(m.id);
      await this.next(this.store.member(memberId)!);
      return true;
    });
  }

  /** One gentle reminder after a day, never at night. */
  tick(now = new Date()): Promise<void> {
    return this.enqueue(async () => {
      if (now.getHours() < 9 || now.getHours() >= 20) return;
      for (const task of this.store.tasks()) {
        if (!["waiting_video", "asking"].includes(task.state) || task.nudged || now.getTime() - task.prompted_at < DAY) continue;
        this.store.prompted(task.id, true);
        await this.say(this.store.member(task.relative_id)!, task.state === "asking"
          ? `Whenever you have a minute, I still have one question about your ${task.dish}.`
          : `No hurry, just a reminder about your ${task.dish} video. I won't ask again.`, task.id);
      }
    });
  }

  /** Picks up recipes that were being studied when the app stopped. */
  resume(): Promise<void> {
    return this.enqueue(async () => {
      for (const t of this.store.tasks().filter((t) => t.state === "studying")) {
        try { await this.study(t.id); } catch (e) { console.error("Resume failed:", explainError(e)); }
      }
    });
  }
}

/** Numbers in the recipe that the relative never said or typed, so a person should confirm them. */
export function numbersToCheck(guide: Guide, said: string): string[] {
  const numbers = (s: string) => s.match(/\d+(?:[.,/]\d+)?/g) ?? [];
  const known = new Set(numbers(said));
  const parts = [...guide.ingredients.map((i) => i.amount ? `${i.name}: ${i.amount}` : ""), ...guide.steps.flatMap((s) => [s.text, s.done_when ?? ""]), ...guide.tips];
  return parts.filter((p) => numbers(p).some((n) => !known.has(n)));
}
