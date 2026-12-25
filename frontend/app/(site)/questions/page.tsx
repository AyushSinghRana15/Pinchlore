import type { Metadata } from "next";
import { Enter } from "@/components/site/Enter";

export const metadata: Metadata = { title: "Questions", description: "Answers about joining, filming, sharing, mistakes and cost." };

const GROUPS: [string, [string, string][]][] = [
  ["Joining", [
    ["Does my grandmother need an account or a password?", "No. The organiser sends her a link. She opens it, taps her name, and she's in. A password or Google is there for anyone who wants one."],
    ["What if her phone is lost or replaced?", "The organiser makes her a new link from the Manage page, and can sign out the old phone at the same time."],
    ["I forgot my password. How do I get back in?", "Ask your organiser for a new link, open it, and choose a new password. If you're the only organiser, use Google or another device that's still signed in, so it's wise to make a second person an organiser too."],
    ["Can someone be in two families?", "Yes, but one browser holds one family at a time. Use another browser or device for the second."],
  ]],
  ["Cooking and filming", [
    ["She doesn't like being filmed. Can she still teach?", "Yes. She can type it or send voice messages. The recipe then has her words and steps, without a video."],
    ["What should the video show?", "Hands and pan are enough. Talking while cooking helps, because Pip listens for amounts and signs that a step is done."],
    ["Which languages work?", "Each person picks their own when they join. English and Hindi have been tested in writing. Understanding real speech hasn't been tested yet, so check any recipe that came from a voice or video."],
  ]],
  ["Trust", [
    ["What if Pip gets something wrong?", "The person who taught the dish can correct any line. Amounts nobody said are marked “please check” until they confirm them."],
    ["Can Pip message people on its own?", "Only to ask the person who makes a dish that someone requested, to pass on answers, and to remind them once. It can't contact anyone outside the family."],
    ["Can another family find our recipes?", "Only the ones you choose to share. Every recipe starts as Family, which the database itself keeps separate. If the person who taught it makes it Social, other people can find that copy."],
  ]],
  ["Sharing with everyone", [
    ["What's the difference between Family and Social?", "A Family recipe is only for your family. A Social recipe has a public copy that anyone can cook, rate, save and comment on."],
    ["Who can share my recipe?", "Only you, if you taught it. An organiser can take it down, but can't share it for you."],
    ["Can I change my mind?", "Yes. Make it Family again and the public copy goes, along with its ratings and comments."],
    ["What if I see something bad?", "Choose Report under the recipe or comment. If three families report the same thing, it's hidden until whoever runs Pinchlore has looked at it."],
  ]],
  ["The project", [
    ["What does it cost?", "Pinchlore doesn't charge anything. Whoever runs the server pays for it and for the AI, which comes to about a cent or two for each dish in our tests."],
    ["Is it finished?", "It's an early version. It works from start to finish in testing, but real families haven't used it yet."],
    ["Can I run it myself?", "Yes. The code and a setup guide are on GitHub."],
  ]],
];

export default function Questions() {
  return (
    <>
      <section className="band title"><h1>Questions people ask first</h1></section>
      <div className="band asked">
        {GROUPS.map(([name, items]) => (
          <section key={name}><h2>{name}</h2><div>{items.map(([q, a]) => <details key={q}><summary>{q}</summary><p>{a}</p></details>)}</div></section>
        ))}
      </div>
      <section className="band closing"><h2>The best question is still “how do you make it?”</h2><Enter /></section>
    </>
  );
}
