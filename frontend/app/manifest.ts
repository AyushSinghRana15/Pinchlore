import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Pinchlore", short_name: "Pinchlore", description: "Family recipes, from the people who make them.",
    id: "/app", start_url: "/app", display: "standalone", background_color: "#FAF8F6", theme_color: "#E9B69D",
    icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml" }],
  };
}
