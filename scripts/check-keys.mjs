// npm run keys: sends one tiny paid request per filled-in key. Never prints a key.
const names = ["OPENCODE_API_KEY", "OPENCODE_API_KEY_VIDEO", "OPENCODE_API_KEY_SPEECH", "OPENCODE_API_KEY_TESTS"];
let failed = false;
for (const name of names) {
  const key = process.env[name]?.trim();
  if (!key) {
    const main = name === names[0];
    console.log(`${name}: ${main ? "empty (required)" : "empty, will use the main key"}`);
    failed ||= main;
    continue;
  }
  try {
    const res = await fetch("https://opencode.ai/inference/anthropic/v1/messages", {
      method: "POST",
      headers: { "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json" },
      body: JSON.stringify({ model: "claude-haiku-5-5", max_tokens: 200, output_config: { effort: "low" }, messages: [{ role: "user", content: "Reply with OK." }] }),
      signal: AbortSignal.timeout(30_000),
    });
    const body = await res.json().catch(() => ({}));
    console.log(`${name}: ${res.ok ? "works" : `failed (${res.status}) ${body.error?.message ?? ""}`}`);
    failed ||= !res.ok;
  } catch (error) {
    console.log(`${name}: could not reach OpenCode (${error.name})`);
    failed = true;
  }
}
process.exitCode = failed ? 1 : 0;
