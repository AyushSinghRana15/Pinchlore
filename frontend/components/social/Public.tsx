"use client";
import { useEffect, useState } from "react";
import { isOpen } from "@/lib/here";
import { ON_SITE } from "@/lib/social";
import { Discover } from "./Discover";
import { SharedRecipe } from "./SharedRecipe";

export function PublicFeed({ cook }: { cook?: string }) {
  const [signedIn, setSignedIn] = useState(false);
  useEffect(() => setSignedIn(isOpen()), []);
  return <Discover key={cook} places={ON_SITE} signedIn={signedIn} cook={cook} />;
}
export const PublicRecipe = ({ id }: { id: string }) => <SharedRecipe id={id} places={ON_SITE} />;
