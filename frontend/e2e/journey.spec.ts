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
const PASSWORD = "warm cumin smells nice";
async function start(browser: Browser, name: string) {
  const id = `ravi${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;
  const page = watched(await (await browser.newContext()).newPage());
  await page.goto("/start");
  await page.getByLabel("Family name").fill(name);
  await page.getByLabel("Your name").fill("Ravi");
  await page.getByLabel("Email").fill(`${id}@example.com`);
  await expect(page.getByLabel("User ID")).toHaveValue(id);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Start our family" }).click();
  await page.getByLabel("Their name").fill("Asha");
  await page.getByRole("button", { name: "Make invite link" }).click();
  const link = await page.locator(".invite code").textContent();
  const other = watched(await (await browser.newContext()).newPage());
  await other.goto(link!);
  await other.getByRole("button", { name: /let me in/ }).click();
  await expect(other.getByRole("heading", { level: 1 })).toContainText("Asha");
  for (const p of [page, other]) await p.getByRole("link", { name: "Chat", exact: true }).click();
  await expect(other.locator(".bubble").first()).toContainText("Pip");
  return { ravi: page, asha: other, id };
}
async function say(page: Page, text: string) {
  await page.getByPlaceholder("Ask for a dish").fill(text);
  await page.getByRole("button", { name: "Send", exact: true }).click();
}
/** On a phone it's behind Family, so the tabs stay easy to tap. */
async function manage(page: Page) {
  await page.getByRole("link", { name: "Family", exact: true }).click();
  await page.getByRole("link", { name: "Invite and manage" }).click();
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
  await manage(ravi);
  ravi.on("dialog", (d) => void d.accept("Goodbye"));
  await ravi.getByRole("button", { name: "Delete the whole family space" }).click();
  await expect(ravi.getByRole("button", { name: "Sign in" })).toBeVisible();
  await asha.reload();
  await expect(asha.getByRole("button", { name: "Sign in" })).toBeVisible();
});

test("signing in on another device, and looking after the family", async ({ browser }) => {
  const { ravi, asha, id } = await start(browser, "Doors");
  const laptop = watched(await (await browser.newContext()).newPage());
  await laptop.goto("/sign-in");
  await laptop.getByLabel("Email or user ID").fill(id);
  await laptop.getByLabel("Password", { exact: true }).fill("not the right one");
  await laptop.getByRole("button", { name: "Sign in" }).click();
  await expect(laptop.getByRole("alert").filter({ hasText: "don't match" })).toBeVisible();
  await laptop.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await laptop.getByRole("button", { name: "Sign in" }).click();
  await expect(laptop.getByRole("heading", { level: 1 })).toContainText("Ravi");

  // Asking from the first screen lands in the chat.
  await laptop.getByLabel("Which dish would you like to learn?").fill("I want to learn Asha's kheer recipe");
  await laptop.getByRole("button", { name: "Ask Pip" }).click();
  await heard(laptop, "I'll ask Asha");
  await heard(asha, "Ravi would love to learn your kheer");

  // Asha has no Manage page, and sets up her own way in.
  await expect(asha.getByRole("link", { name: "Manage", exact: true })).toHaveCount(0);
  await asha.goto("/app#account");
  await asha.getByRole("button", { name: "Set up" }).click();
  await asha.getByLabel("Email").fill(`asha.${id}@example.com`);
  await asha.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await asha.getByRole("button", { name: "Save", exact: true }).click();
  await expect(asha.getByText("You can use it to sign in on any device")).toBeVisible();

  ravi.on("dialog", (d) => void d.accept());
  await manage(ravi);
  await expect(ravi.locator(".people li").filter({ hasText: "Asha" })).toContainText("1 request waiting");
  await expect(ravi.getByText("kheer")).toHaveCount(0);
  await ravi.getByLabel("Your helper's name").fill("Chotu");
  await ravi.getByRole("button", { name: "Save settings" }).click();
  await expect(asha.getByRole("heading", { name: "Notifications" }).or(asha.getByText("Your details"))).not.toHaveCount(0);
  await ravi.getByText("Options", { exact: true }).click();
  await ravi.getByRole("button", { name: "Take away access" }).click();
  await expect(ravi.getByText("can't get in until you send a new link")).toBeVisible();
  await asha.reload();
  await expect(asha.getByRole("button", { name: "Sign in" })).toBeVisible();
  await ravi.getByRole("link", { name: "Home", exact: true }).click();
  await expect(ravi.getByRole("button", { name: "Ask Chotu" })).toBeVisible();
});

test("every screen fits a small phone", async ({ browser }) => {
  const { ravi } = await start(browser, "Averylongfamilynamethatneverseemstostop");
  await ravi.setViewportSize({ width: 320, height: 640 });
  for (const to of ["", "chat", "recipes", "family", "manage", "account"]) {
    await ravi.goto(`/app#${to}`);
    await expect(ravi.locator(".stage")).toBeVisible();
    expect(await ravi.evaluate(() => Math.max(...[document.documentElement, ...document.querySelectorAll(".scroll")].map((e) => e.scrollWidth - e.clientWidth))), `${to || "home"} scrolls sideways`).toBeLessThanOrEqual(0);
  }
});

test("sharing a recipe with everyone, and another family rating it", async ({ browser }) => {
  const [{ ravi, asha }, { ravi: lee }] = await Promise.all([start(browser, "Sharers"), start(browser, "Tasters")]);
  const dish = `dal${Date.now().toString(36)}`;
  await say(ravi, `I want to learn Asha's ${dish} recipe`);
  await heard(asha, `learn your ${dish}`);
  await say(asha, "Boil it slowly, then fry onions and pour them over");
  await heard(asha, "main ingredient");
  await say(asha, "One cup");
  await heard(asha, "How can you tell");
  await say(asha, "When it smells nutty");
  await heard(asha, "saved in the family library");

  await ravi.getByRole("link", { name: "Recipes", exact: true }).click();
  await ravi.locator(".library").getByRole("link", { name: new RegExp(dish) }).click();
  await expect(ravi.getByRole("heading", { name: "Steps" })).toBeVisible();
  await expect(ravi.getByRole("button", { name: /Social/ })).toHaveCount(0); // only the teacher decides

  await asha.getByRole("link", { name: "Recipes", exact: true }).click();
  await asha.locator(".library").getByRole("link", { name: new RegExp(dish) }).click();
  await expect(asha.locator(".sharing").getByRole("button", { name: /^Family/ })).toHaveAttribute("aria-pressed", "true");
  await asha.route("**/api/social/me", async (route) => { await new Promise((r) => setTimeout(r, 800)); await route.continue(); });
  await asha.locator(".sharing").getByRole("button", { name: /^Social/ }).click();
  await expect(asha.getByRole("region", { name: "Exactly what will be shared" })).toContainText("One cup");
  await asha.getByLabel("Your public name").fill("Grandma A");
  await asha.waitForTimeout(1200);
  await expect(asha.getByLabel("Your public name")).toHaveValue("Grandma A"); // a slow reply once wiped this
  await asha.getByRole("button", { name: "Share with everyone" }).click();
  await expect(asha.locator(".sharing").getByRole("button", { name: /^Social/ })).toHaveAttribute("aria-pressed", "true");

  const stranger = watched(await (await browser.newContext()).newPage());
  await stranger.goto("/recipes");
  await stranger.getByLabel("Search shared recipes").fill(dish);
  await stranger.getByRole("link", { name: new RegExp(dish) }).click();
  await expect(stranger.getByRole("link", { name: "Grandma A" })).toBeVisible();
  await expect(stranger.getByText("Sharers")).toHaveCount(0);
  await expect(stranger.getByRole("link", { name: "Sign in" }).last()).toBeVisible();

  await lee.getByRole("link", { name: "Discover", exact: true }).click();
  await lee.getByLabel("Search shared recipes").fill(dish);
  await lee.getByRole("link", { name: new RegExp(dish) }).click();
  await lee.getByRole("button", { name: "Save", exact: true }).click();
  await expect(lee.getByRole("button", { name: "Saved", exact: true })).toBeVisible();
  await lee.getByLabel("4 stars").check({ force: true });
  await lee.getByLabel("What did you change").fill("Worth the wait");
  await lee.getByLabel("Your public name").fill("Lee");
  await lee.getByRole("button", { name: "Post my rating" }).click();
  await expect(lee.locator(".said-list").getByText("Worth the wait")).toBeVisible();
  await expect(lee.getByText("from 1 rating")).toBeVisible();
  await lee.getByRole("link", { name: "Recipes", exact: true }).click();
  await lee.getByRole("button", { name: "Social", exact: true }).click();
  await expect(lee.locator(".library").getByRole("link", { name: new RegExp(dish) })).toBeVisible();

  await asha.getByRole("link", { name: "Home", exact: true }).click();
  await expect(asha.getByText("1 new rating")).toBeVisible();
  await asha.getByRole("link", { name: "Recipes", exact: true }).click();
  await asha.locator(".library").getByRole("link", { name: new RegExp(dish) }).click();
  asha.once("dialog", (d) => void d.accept());
  await asha.locator(".sharing").getByRole("button", { name: /^Family/ }).click();
  await expect(asha.locator(".sharing").getByRole("button", { name: /^Family/ })).toHaveAttribute("aria-pressed", "true");
  await stranger.reload();
  await expect(stranger.getByText("isn't shared any more")).toBeVisible();
});
