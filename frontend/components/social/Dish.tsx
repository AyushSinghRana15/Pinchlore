import type { Places, PostCard } from "@/lib/social";
import { picture } from "@/lib/social";
import { Tilt } from "../Tilt";
import { Stars } from "./Stars";

export function Dish({ post, places, onSave }: { post: PostCard; places: Places; onSave?: (on: boolean) => void }) {
  return (
    <li className="dish">
      <Tilt by={8}>
        <a href={places.dish(post.id)}>
          {post.picture ? <img src={picture(post.id)} alt="" loading="lazy" style={{ viewTransitionName: `post-${post.id}` }} /> : <span className="no-video words">{post.title}</span>}
          <strong>{post.title}</strong>
        </a>
      </Tilt>
      <a className="by" href={places.cook(post.cook_id)}><b className="face" aria-hidden="true">{[...post.cook][0]}</b>{post.cook}</a>
      <div className="row"><Stars stars={post.stars} ratings={post.ratings} />
        {onSave && !post.ours && <button className="keep" aria-pressed={post.saved} aria-label={`Save ${post.title}`} onClick={() => onSave(!post.saved)}>
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h12v18l-6-4.5L6 21z" /></svg>{post.saved ? "Saved" : "Save"}
        </button>}
      </div>
    </li>
  );
}
