import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import "@fontsource-variable/baloo-2/index.css";
import "@fontsource/mukta/400.css";
import "@fontsource/mukta/600.css";
import "@fontsource/mukta/700.css";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Pinchlore: family recipes, from the people who make them", template: "%s | Pinchlore" },
  description: "A private helper that asks your relatives how they make their dishes, and keeps the video, the steps and their own words for your family.",
  icons: "/icon.svg",
};
export const viewport: Viewport = {
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#143D2F" },
    { media: "(prefers-color-scheme: dark)", color: "#1E1913" },
  ],
};

export default function Layout({ children }: { children: ReactNode }) {
  return <html lang="en"><body>{children}</body></html>;
}
