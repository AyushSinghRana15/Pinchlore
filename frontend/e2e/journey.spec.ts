import { execFileSync } from "node:child_process";
import { type Browser, expect, type Page, test } from "@playwright/test";

let clip = "";
test.beforeAll(({}, info) => {
  clip = info.outputPath("clip.mp4");
  execFileSync("mkdir", ["-p", info.outputDir]);
  execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=640x360:d=4:r=10", "-f", "lavfi", "-i", "sine=d=4", "-shortest", clip]);
});

function watched(page: Page) {
  page.on("pageerror", (e) => { throw e; });
  return page;
}
async function start(browser: Browser, name: string) {
  const page = watched(await (await browser.newContext()).newPage());
  await page.goto("/start");
  await page.getByLabel("Family name").fill(name);
  await page.getByLabel("Your name").fill("Ravi");
  await page.getByRole("button", { name: "Start our family" }).click();
  await page.getByLabel("Their name").fill("Asha");
  await page.getByRole("button", { name: "Make invite link" }).click();
  const link = await page.locator(".invite code").textContent();
  const other = watched(await (await browser.newContext()).newPage());
  await other.goto(link!);
  await other.getByRole("button", { name: /let me in/ }).click();
  await expect(other.locator(".bubble").first()).toContainText("Pip");
  await page.getByRole("link", { name: "Chat" }).click();
  return { ravi: page, asha: other };
}
async function say(page: Page, text: string) {
  await page.getByPlaceholder("Ask for a dish").fill(text);
  await page.getByRole("button", { name: "Send", exact: true }).click();
}
const heard = (page: Page, text: string) => expect(page.locator(".bubble.agent").filter({ hasText: text }).last()).toBeVisible();

test("a filmed recipe, a try, a question and a correction", async ({ browser }) => {
  const { ravi, asha } = await start(browser, "Journey");
  await say(ravi, "I want to learn Asha's dal recipe");
  await heard(asha, "Ravi would love to learn your dal");

  await asha.getByRole("button", { name: "Send your dal video" }).click();
  const chooser = asha.waitForEvent("filechooser");
  await asha.getByRole("button", { name: "I agree" }).click();
  await (await chooser).setFiles(clip);
  await heard(asha, "main ingredient");
  await say(asha, "A small steel cup");
  await heard(asha, "How can you tell");
  await say(asha, "When it stops foaming");
  await heard(asha, "saved in the family library");

  await ravi.getByRole("link", { name: "Open the recipe" }).click();
  await expect(ravi.getByRole("heading", { name: "Asha's dal" })).toBeVisible();
  await ravi.getByRole("button", { name: /Watch at/ }).first().click();
  await expect.poll(() => ravi.locator("video").first().evaluate((v: HTMLVideoElement) => v.currentTime)).toBeGreaterThan(0);

  await ravi.getByRole("button", { name: "Send a video of my try" }).click();
  const mine = ravi.waitForEvent("filechooser");
  await ravi.getByRole("button", { name: "I agree" }).click();
  await (await mine).setFiles(clip);
  await ravi.getByRole("button", { name: "Ask Asha if this matters" }).click();
  await expect(ravi.getByText("Pip is asking Asha")).toBeVisible();
  await heard(asha, "the onions stayed pale");
  await expect(asha.locator(".clips video")).toHaveCount(2);
  await say(asha, "Yes, wait until they are brown");
  await expect(ravi.locator("dd").filter({ hasText: "wait until they are brown" })).toBeVisible();

  await asha.getByRole("link", { name: "Recipes", exact: true }).click();
  await asha.getByRole("link", { name: /Asha's dal/ }).click();
  await asha.getByRole("button", { name: /orrect it/ }).click();
  await asha.getByLabel("Name").fill("Asha's Sunday dal");
  await asha.getByRole("button", { name: "Save" }).click();
  await expect(asha.getByRole("heading", { name: "Asha's Sunday dal" })).toBeVisible();
  await ravi.goBack();
  await ravi.getByRole("link", { name: "Recipes", exact: true }).click();
  await ravi.getByLabel("Search recipes").fill("sunday");
  await expect(ravi.getByRole("link", { name: /Sunday dal/ })).toBeVisible();

  asha.on("dialog", (d) => void d.accept());
  await asha.getByRole("button", { name: "Delete" }).click();
  await expect(asha.getByText("No recipes yet")).toBeVisible();
});

test("a voice message", async ({ browser }) => {
  const { ravi } = await start(browser, "Voice");
  // Chrome's own fake microphone hangs on some Macs, so a tone stands in for a voice.
  await ravi.evaluate(() => {
    navigator.mediaDevices.getUserMedia = async () => {
      const sound = new AudioContext(), tone = sound.createOscillator(), out = sound.createMediaStreamDestination();
      tone.connect(out); tone.start();
      return out.stream;
    };
  });
  await ravi.getByRole("button", { name: "Record a voice message" }).click();
  await ravi.getByRole("button", { name: "I agree" }).click();
  await expect(ravi.getByRole("timer")).toHaveText("0:02");
  await ravi.getByRole("button", { name: "Send", exact: true }).click();
  await expect(ravi.locator(".bubble.member").filter({ hasText: "Practice recording" })).toBeVisible();
  await expect(ravi.locator(".bubble audio")).toHaveCount(1);
});

test("deleting the whole family space", async ({ browser }) => {
  const { ravi, asha } = await start(browser, "Goodbye");
  await ravi.getByRole("link", { name: "Family" }).click();
  ravi.on("dialog", (d) => void d.accept("Goodbye"));
  await ravi.getByRole("button", { name: "Delete the whole family space" }).click();
  await expect(ravi.getByRole("button", { name: "Start our family" })).toBeVisible();
  await asha.reload();
  await expect(asha.getByRole("button", { name: "Start our family" })).toBeVisible();
});
