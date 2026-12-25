import type { Metadata } from "next";
import { StartFamily } from "@/components/StartFamily";

export const metadata: Metadata = { title: "Start your family" };

export default function Start() {
  return (
    <section className="band begin">
      <div>
        <h1>Start your family&apos;s space</h1>
        <p>You&apos;ll be the organiser. Next, you can make a personal link for each relative and send it however you usually talk.</p>
        <p className="small">Already invited? Open the link your organiser sent you. You don&apos;t need to start a new space.</p>
      </div>
      <StartFamily />
    </section>
  );
}
