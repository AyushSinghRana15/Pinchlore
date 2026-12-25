import type { Family } from "@/lib/api";

export function People({ family }: { family: Family }) {
  const organiser = family.members.find((m) => m.id === family.me)?.organiser;
  return (
    <div className="scroll">
      <div className="heading"><h1>Your family</h1>{organiser && <a className="primary" href="#manage">Invite and manage</a>}</div>
      <ul className="faces">
        {family.members.map((m) => (
          <li key={m.id}>
            <b aria-hidden="true">{[...m.name][0]}</b>
            <strong>{m.name}{m.id === family.me && " (you)"}</strong>
            <span className="soft">{[m.relation, m.language, m.organiser ? "Organiser" : m.joined ? "" : "Not joined yet"].filter(Boolean).join(", ")}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
