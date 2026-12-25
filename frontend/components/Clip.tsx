import { recording } from "@/lib/api";

/** A video that opens at the moment being talked about. */
export function Clip({ label, id, at }: { label: string; id: string; at: number | null }) {
  return (
    <figure>
      <video controls playsInline preload="metadata" src={`${recording(id)}${at ? `#t=${at}` : ""}`} aria-label={label} />
      <figcaption>{label}</figcaption>
    </figure>
  );
}
