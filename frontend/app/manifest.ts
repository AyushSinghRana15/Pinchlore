import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Pinchlore", short_name: "Pinchlore", description: "Family recipes, from the people who make them.",
    id: "/app", start_url: "/app", display: "standalone", background_color: "#F6F8F4", theme_color: "#143D2F",
    icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml" }],
  };
}
