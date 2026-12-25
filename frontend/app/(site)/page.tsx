import { Compare } from "@/components/site/Compare";
import { Enter } from "@/components/site/Enter";
import { Kitchen } from "@/components/site/Kitchen";
import { Pan } from "@/components/site/Pan";
import { Tilt } from "@/components/Tilt";

const KEPT = [
  ["Watch the moment", "Each step opens the video at the second it happens."],
  ["Know when it's ready", "“Cook until done” becomes “dark brown, darker than you think.”"],
  ["See what nobody said", "If no one mentioned the salt, the recipe says so. It never guesses."],
];
const WAYS = [
  ["Everyone answers in their own time", "She can reply on Sunday morning. You can read it after work, in another country."],
  ["Nobody explains the same dish twice", "An answer to one cousin is there for the next one who asks."],
  ["Each person uses their own language", "She can write in Hindi while you read in English."],
  ["No is a fine answer", "Anyone can skip a question or keep a dish to themselves. Video requests get one gentle reminder, never more."],
];

export default function Home() {
  return (
    <>
      <section className="band hero">
        <div>
          <h1>Learn the dish from the person who makes it</h1>
          <p>Pinchlore is a private helper for your family. It asks your grandmother to film her dal, asks about the parts she forgot to say, and keeps the whole recipe for everyone.</p>
          <div className="actions"><Enter /><a className="plain" href="/how-it-works">See how it works</a></div>
          <p className="small">Works in the browser on phones and laptops.</p>
        </div>
        <div className="scene">
          <Kitchen>
            <Pan />
            <p className="said one">How dark should the onions be?</p>
            <p className="said two">Darker than you think.</p>
          </Kitchen>
        </div>
      </section>

      <section className="band try">
        <Tilt><Compare /></Tilt>
        <div>
          <h2>Yours came out paler. Does that matter?</h2>
          <p>Film your own try. Pip, your family&apos;s helper, looks for what&apos;s different. If you want to know more, it asks the person who would know.</p>
          <div className="talk">
            <p className="said">Ravi tried your dal, and the onions stayed pale. Does that matter?</p>
            <p className="said back">Yes, it matters! Ten more minutes on a low flame.</p>
            <p className="said">Thank you. I&apos;ve told Ravi and added it to the recipe.</p>
          </div>
        </div>
      </section>

      <section className="band kept">
        <h2>The video, the steps and her own words, in one place</h2>
        <Tilt by={4}><picture className="product">
          <source media="(max-width: 700px) and (prefers-color-scheme: dark)" srcSet="/site/recipe-phone-dark.jpg" />
          <source media="(max-width: 700px)" srcSet="/site/recipe-phone.jpg" />
          <source media="(prefers-color-scheme: dark)" srcSet="/site/recipe-dark.jpg" />
          <img src="/site/recipe.jpg" width={1280} height={800} alt="Asha's Sunday dal in Pinchlore: her video and ingredients beside the steps, each with a button that opens the video at that moment" />
        </picture></Tilt>
        <dl className="three">{KEPT.map(([name, text]) => <div key={name}><dt>{name}</dt><dd>{text}</dd></div>)}</dl>
      </section>

      <section className="band ways">
        <h2>Made for the way families actually talk</h2>
        <dl>{WAYS.map(([name, text]) => <div key={name}><dt>{name}</dt><dd>{text}</dd></div>)}</dl>
      </section>

      <section className="band own">
        <div>
          <h2>Your family&apos;s space is only your family&apos;s</h2>
          <p>People join with a personal link that works once. A recipe stays in the family unless the person who taught it decides to share it, and they can take it back or delete it.</p>
          <a className="plain" href="/privacy">What happens to your videos</a>
        </div>
        <div className="last">
          <h2>Who makes the dish you miss?</h2>
          <p>Start a space, send them a link, and ask.</p>
          <Enter />
        </div>
      </section>
    </>
  );
}
