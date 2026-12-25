import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "Pinchlore", short_name: "Pinchlore", description: "Family recipes, from the people who make them.",
    start_url: "/", display: "standalone", background_color: "#FFF8EC", theme_color: "#FFF8EC",
    icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml" }],
  };
}
