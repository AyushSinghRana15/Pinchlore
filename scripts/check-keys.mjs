// npm run keys: asks OpenRouter about each key (free), then sends one tiny paid request with the main key.
// Never prints a key.
const names = ["OPENROUTER_API_KEY", "OPENROUTER_API_KEY_VIDEO", "OPENROUTER_API_KEY_SPEECH", "OPENROUTER_API_KEY_TESTS"];
const MODEL = "anthropic/claude-haiku-5.5";
let failed = false;

async function call(path, key, body) {
  const res = await fetch(`https://openrouter.ai/api/v1/${path}`, {
    method: body ? "POST" : "GET",
    headers: { authorization: `Bearer ${key}`, "content-type": "application/json" },
    body: body && JSON.stringify(body),
    signal: AbortSignal.timeout(30_000),
  });
  const json = await res.json().catch(() => ({}));
  return { ok: res.ok && !json.error, problem: `failed (${res.status}) ${json.error?.message ?? ""}`, data: json.data ?? json };
}

for (const name of names) {
  const key = process.env[name]?.trim();
  const main = name === names[0];
  if (!key) {
    console.log(`${name}: ${main ? "empty (required)" : "empty, will use the main key"}`);
    failed ||= main;
    continue;
  }
  // Another company's key is never sent to OpenRouter.
  if (!key.startsWith("sk-or-")) {
    console.log(`${name}: not an OpenRouter key, which starts with sk-or- (not sent)`);
    failed = true;
    continue;
  }
  try {
    const about = await call("key", key);
    if (!about.ok) { console.log(`${name}: ${about.problem}`); failed = true; continue; }
    const { is_free_tier, limit_remaining, free_model_daily_requests: free } = about.data;
    const notes = [
      is_free_tier ? "no credits bought yet" : "credits bought",
      limit_remaining != null && `$${limit_remaining} left on this key's limit`,
      free && `${free.remaining} of ${free.limit} free-model requests left today`,
    ].filter(Boolean);
    console.log(`${name}: valid (${notes.join(", ")})`);
    if (main) {
      const reply = await call("chat/completions", key, { model: MODEL, max_tokens: 200, provider: { zdr: true }, messages: [{ role: "user", content: "Reply with OK." }] });
      console.log(`  ${MODEL}: ${reply.ok ? "works" : reply.problem}`);
      failed ||= !reply.ok;
    }
  } catch (error) {
    console.log(`${name}: could not reach OpenRouter (${error.name})`);
    failed = true;
  }
}
process.exitCode = failed ? 1 : 0;
