import type { ReactNode } from "react";
import { Enter, SignInLink } from "@/components/site/Enter";
import "./site.css";

const PAGES = [["/", "Home"], ["/recipes", "Recipes"], ["/how-it-works", "How it works"], ["/privacy", "Privacy"], ["/questions", "Questions"]] as const;
const links = PAGES.map(([to, name]) => <a key={to} href={to}>{name}</a>);

export default function SiteLayout({ children }: { children: ReactNode }) {
  return (
    <div className="site">
      <a className="skip" href="#content">Skip to the page</a>
      <header className="band bar">
        <a className="logo" href="/"><img src="/icon.svg" alt="" width={40} height={40} />Pinchlore</a>
        <nav aria-label="Pages">{links}</nav>
        <SignInLink />
        <Enter />
      </header>
      <main id="content">{children}</main>
      <footer className="band foot">
        <p><strong>Pinchlore</strong><br />Family recipes, from the people who make them.</p>
        <nav aria-label="More">{links}<a href="/start">Start a family</a><a href="/sign-in">Sign in</a><a href="https://github.com/AyushSinghRana15/Pinchlore">Code on GitHub</a></nav>
      </footer>
    </div>
  );
}
