import type { Metadata } from "next";

export const metadata: Metadata = { title: "Privacy", description: "Who can see your family's videos and recipes, where they go, and how to delete them." };

const SEES: [string, string][] = [
  ["Your chat with Pip", "Only you. Answers you give about your own dish join its recipe"],
  ["A finished recipe and its video", "Everyone in your family"],
  ["A recipe you make Social", "Anyone on the internet, under the public name you choose. The picture and video only if you add them"],
  ["A rating or comment you post", "Anyone on the internet, under your public name"],
  ["A recipe that isn't finished", "Only the person teaching it"],
  ["A video of your own try", "Only you, until you ask about it. Then the person who taught the dish sees it too"],
  ["Your voice messages", "Only you can play them. If one answers a question about your dish, the words join its recipe"],
];
const PARTS: [string, string[]][] = [
  ["What goes to an AI", [
    "To understand messages and recipes, the text, the sound and still pictures from videos are sent to an AI. The video file itself isn't.",
    "They go through a company called OpenRouter. Pinchlore only allows AI providers that don't keep what they're sent.",
    "In practice mode, nothing is sent to an AI. The app tells you when it's in practice mode.",
  ]],
  ["What Pinchlore removes or never collects", [
    "Location and other hidden details are removed from videos.",
    "There are no ads and no visitor tracking on these pages or in the app.",
    "Notifications only say that there's a message, never what it says.",
    "Technical records used to fix problems hold ids and timings, not your words.",
  ]],
  ["Sharing with everyone", [
    "Every recipe starts as Family. Only the person who taught it can make it Social, and they see exactly what will be public first.",
    "Your family's name, your chats and your family's tries are never shared. An answer you gave Pip is shared only if it became part of the recipe.",
    "Making it Family again removes the public copy, its ratings and its video. Copies other people made or saved elsewhere can't be taken back.",
  ]],
  ["Deleting", [
    "The person who taught a recipe can delete it, with its videos and history.",
    "Anyone can delete themselves and everything they added. The organiser can delete the whole family space.",
    "Deleted things can stay in encrypted backups for up to 30 days. Then they're gone from there too.",
  ]],
  ["Getting in", [
    "Each invite link works once, for 7 days, and signs in one person. Send it only to them.",
    "You can add a password or connect Google, but you don't have to. Passwords are stored scrambled, so nobody can read them, not even the person running the server.",
    "If you connect Google, Pinchlore keeps your Google ID and email address and nothing else. Google learns that you use this site.",
    "If a phone is lost, the organiser can make a new link and sign out the old phone. You're always told when a link is made or a way to sign in is added.",
    "Organisers see who has joined, how many devices they use and how many recipes they've taught. They can't see chats, unfinished recipes or tries.",
    "Your browser keeps one cookie to stay signed in, and a small note that a family is open here. Neither is used for anything else.",
  ]],
];

export default function Privacy() {
  return (
    <>
      <section className="band title"><h1>Your family&apos;s kitchen has a door</h1><p>Who sees what, where it goes, and how to take it back.</p></section>
      <section className="band sees">
        <h2>Who can see it</h2>
        <dl>{SEES.map(([what, who]) => <div key={what}><dt>{what}</dt><dd>{who}</dd></div>)}</dl>
        <p className="small">Whoever runs the server that Pinchlore is on can technically reach what&apos;s stored there. Only join a space run by someone you trust.</p>
      </section>
      <section className="band parts">{PARTS.map(([name, facts]) => <div key={name}><h2>{name}</h2><ul>{facts.map((f) => <li key={f}>{f}</li>)}</ul></div>)}</section>
    </>
  );
}
