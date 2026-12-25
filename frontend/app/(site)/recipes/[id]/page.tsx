import type { Metadata } from "next";
import { PublicRecipe } from "@/components/social/Public";
import type { Post } from "@/lib/social";

type Props = { params: Promise<{ id: string }> };

/** Gives links sent in chats a title and picture. Asks the API directly, inside the server's own network. */
export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { id } = await params;
  if (!/^[0-9a-f-]{36}$/.test(id)) return { title: "Shared recipe" };
  try {
    const reply = await fetch(`${process.env.API_URL ?? "http://api:8000"}/api/social/${id}`, { cache: "no-store", signal: AbortSignal.timeout(2000) });
    if (!reply.ok) return { title: "Shared recipe", robots: { index: false } };
    const post = (await reply.json()) as Post, site = process.env.PUBLIC_URL ?? "http://localhost:4310";
    return {
      title: `${post.title} by ${post.cook}`, description: post.summary, metadataBase: new URL(site),
      openGraph: { title: post.title, description: post.summary, images: post.picture ? [`/api/social/${id}/picture`] : undefined },
    };
  } catch { return { title: "Shared recipe" }; }
}

export default async function SharedPage({ params }: Props) {
  return <section className="band"><PublicRecipe id={(await params).id} /></section>;
}
