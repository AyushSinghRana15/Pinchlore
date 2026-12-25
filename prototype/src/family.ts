// npm run family -- "Singh" "Asha:Grandmother:Hindi" "Ravi:Grandson:English"
import path from "node:path";
import { createFamily } from "./store.ts";

const [name, ...people] = process.argv.slice(2);
if (!name || people.length < 2) {
  console.error('Usage: npm run family -- "Family name" "Name:Relation:Language" "Name:Relation:Language" ...');
  process.exit(1);
}
const parsed = people.map((p) => {
  const [n, relation = "Family member", language = "English"] = p.split(":").map((s) => s.trim());
  if (!n) { console.error(`Missing name in "${p}"`); process.exit(1); }
  return { name: n, relation, language };
});
const base = process.env.BASE_URL ?? `http://localhost:${process.env.PORT ?? 4300}`;
const { links } = createFamily(process.env.DATA_DIR ?? path.resolve("data"), name, process.env.AGENT_NAME ?? "Pip", parsed);
console.log(`\nThe ${name} family is ready. Each link is private: anyone who has it can act as that person.\n`);
for (const l of links) console.log(`${l.name} (${l.relation}, ${l.language})\n  ${base}/m/${l.id}/#${l.token}\n`);
