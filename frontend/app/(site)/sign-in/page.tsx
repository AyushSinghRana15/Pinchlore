import type { Metadata } from "next";
import { SignIn } from "@/components/SignIn";

export const metadata: Metadata = { title: "Sign in" };

export default function SignInPage() {
  return (
    <section className="band begin">
      <div>
        <h1>Welcome back to the kitchen</h1>
        <p>Sign in with your email or your user ID.</p>
        <p className="small">Joined with a link and never chose a password? Ask your family organiser for a new link.</p>
        <p className="small">New here? <a href="/start">Start your family</a></p>
      </div>
      <SignIn />
    </section>
  );
}
