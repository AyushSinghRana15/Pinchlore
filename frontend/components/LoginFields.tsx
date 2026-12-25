import { useState } from "react";
import { PasswordField } from "./PasswordField";

/** An email, a user ID to use in its place, and a new password. The ID is suggested from the email until it's changed. */
export function LoginFields({ email = "", userId = "" }: { email?: string; userId?: string }) {
  const [id, setId] = useState(userId);
  const [own, setOwn] = useState(!!userId);
  return (
    <>
      <label>Email<input name="email" type="email" required maxLength={254} autoComplete="email" autoCapitalize="none" defaultValue={email}
        onChange={(e) => { if (!own) setId(e.target.value.split("@")[0].toLowerCase().replace(/[^a-z0-9._-]/g, "").replace(/^[._-]+/, "")); }} /></label>
      <div className="field"><label htmlFor="user-id">User ID</label><input id="user-id" aria-describedby="user-id-hint" name="user_id" value={id} maxLength={64} autoComplete="username" autoCapitalize="none" autoCorrect="off" spellCheck={false}
        onChange={(e) => { setOwn(true); setId(e.target.value); }} /><span id="user-id-hint" className="soft">A short name you can type instead of your email.</span></div>
      <PasswordField label="Password" fresh hint="At least 10 characters. Three or four words together work well." />
    </>
  );
}

export function readLogin(form: FormData) {
  const get = (key: string) => String(form.get(key) ?? "");
  return { email: get("email").trim(), user_id: get("user_id").trim(), password: get("password") };
}
