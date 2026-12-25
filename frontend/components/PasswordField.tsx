import { useId, useState } from "react";

export function PasswordField({ label, name = "password", fresh = false, hint }: { label: string; name?: string; fresh?: boolean; hint?: string }) {
  const id = useId();
  const [shown, setShown] = useState(false);
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <span className="secret">
        <input id={id} aria-describedby={hint && `${id}-hint`} name={name} type={shown ? "text" : "password"} required minLength={fresh ? 10 : undefined} maxLength={200} autoComplete={fresh ? "new-password" : "current-password"} autoCapitalize="none" />
        <button type="button" className="quiet" aria-pressed={shown} aria-label="Show the password" onClick={() => setShown(!shown)}>{shown ? "Hide" : "Show"}</button>
      </span>
      {hint && <span id={`${id}-hint`} className="soft">{hint}</span>}
    </div>
  );
}
