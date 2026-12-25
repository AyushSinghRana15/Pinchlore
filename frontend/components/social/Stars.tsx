const STAR = "M12 2.6l2.9 5.9 6.5.9-4.7 4.6 1.1 6.5L12 17.4l-5.8 3.1 1.1-6.5L2.6 9.4l6.5-.9z";

/** An average, said in words for anyone who can't see the stars. */
export function Stars({ stars, ratings }: { stars: number | null; ratings: number }) {
  if (stars === null) return <span className="soft">No ratings yet</span>;
  return (
    <span className="stars">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d={STAR} /></svg>
      <span><b>{stars.toFixed(1)}</b><span className="soft"> from {ratings} {ratings === 1 ? "rating" : "ratings"}</span></span>
    </span>
  );
}

/** Five real radio buttons, so arrow keys and screen readers work as usual. */
export function StarPicker({ value, onChange }: { value: number; onChange: (stars: number) => void }) {
  return (
    <fieldset className="pick">
      <legend>Your rating</legend>
      {[1, 2, 3, 4, 5].map((n) => (
        <label key={n} className={n <= value ? "on" : undefined}>
          <input type="radio" name="stars" value={n} checked={n === value} onChange={() => onChange(n)} aria-label={n === 1 ? "1 star" : `${n} stars`} />
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d={STAR} /></svg>
        </label>
      ))}
    </fieldset>
  );
}
