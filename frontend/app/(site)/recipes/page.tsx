import type { Metadata } from "next";
import { PublicFeed } from "@/components/social/Public";

export const metadata: Metadata = { title: "Shared recipes", description: "Recipes from families who chose to share them. Cook one and rate it." };

export default async function Recipes({ searchParams }: { searchParams: Promise<{ cook?: string }> }) {
  return <section className="band"><PublicFeed cook={(await searchParams).cook} /></section>;
}
