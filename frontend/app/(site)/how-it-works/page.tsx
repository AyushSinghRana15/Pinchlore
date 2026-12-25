import type { Metadata } from "next";
import { Enter } from "@/components/site/Enter";

export const metadata: Metadata = { title: "How it works", description: "How a dish travels from the person who makes it to everyone in the family." };

const STEPS: { name: string; text: string; talk: [who: string, words: string][] }[] = [
  { name: "You ask for a dish", text: "Write or say what you'd like to learn, and who makes it. Pip is your family's helper, and your chat with it is private.",
    talk: [["", "I want to learn Asha's dal"], ["Pip", "Lovely choice. I'll ask Asha and send you the recipe when it's ready."]] },
  { name: "She films it the next time she cooks", text: "Hands and pan are enough, and she can talk as she goes. If filming isn't for her, she can explain it in words. Pip waits up to two weeks for a reply and reminds her once.",
    talk: [["Pip", "Ravi would love to learn your dal. Next time you make it, could you film it and send it to me here?"]] },
  { name: "Pip asks what was left out", text: "People who know a dish by heart skip the parts that feel obvious. Pip asks up to five short questions, one at a time, and any of them can be skipped.",
    talk: [["Pip", "How can you tell when the onions are ready?"], ["Asha", "Dark brown, darker than you think."]] },
  { name: "The recipe is saved for everyone", text: "It has the video, ingredients, steps, tips and her answers in her own words. She can correct it at any time, and earlier versions are kept.",
    talk: [["Pip", "Asha shared it! Here's Asha's Sunday dal."]] },
  { name: "You cook it and film your try", text: "Pip puts your video beside hers and shows you what looked different. Only you see this, unless you choose to ask her about it.",
    talk: [["Pip", "I watched your dal. I noticed something you may want to ask Asha about."]] },
  { name: "Her answer makes the recipe better", text: "She sees both clips and says whether the difference matters. What she says joins the recipe, so the next person starts ahead of you.",
    talk: [["Asha", "Yes, it matters! Ten more minutes on a low flame."]] },
];
const NEEDS = [
  ["A phone or laptop with a browser", "There's no app store. On an iPhone, add Pinchlore to the Home Screen if you want notifications."],
  ["One person to start the family", "They become the organiser and send each relative a personal link. There are no passwords to remember."],
  ["Videos of up to 20 minutes", "Voice messages can be up to 5 minutes. If the connection drops while sending, it carries on from where it stopped."],
];

export default function HowItWorks() {
  return (
    <>
      <section className="band title"><h1>From her hands to your kitchen</h1><p>One dish, from the first message to the second attempt.</p></section>
      <ol className="band journey">
        {STEPS.map((s) => (
          <li key={s.name}>
            <div><h2>{s.name}</h2><p>{s.text}</p></div>
            <div className="talk">{s.talk.map(([who, words]) => <p key={words} className={who === "Pip" ? "said" : "said back"}>{who && <b>{who}</b>}{words}</p>)}</div>
          </li>
        ))}
      </ol>
      <section className="band ways">
        <h2>What you need</h2>
        <dl>{NEEDS.map(([name, text]) => <div key={name}><dt>{name}</dt><dd>{text}</dd></div>)}</dl>
      </section>
      <section className="band closing"><h2>Pick the dish, and we&apos;ll do the asking</h2><Enter /></section>
    </>
  );
}
