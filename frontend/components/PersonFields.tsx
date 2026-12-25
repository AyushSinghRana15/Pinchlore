export function PersonFields({ you, person }: { you: boolean; person?: { name: string; relation: string; language: string } }) {
  return (
    <>
      <label>{you ? "Your name" : "Their name"}<input name="name" required maxLength={80} autoComplete={you ? "name" : "off"} defaultValue={person?.name} /></label>
      <label>{you ? "Who you are in the family" : "Who they are in the family"}<input name="relation" maxLength={80} placeholder={you ? "Grandson" : "Grandmother"} defaultValue={person?.relation} /></label>
      <label>{you ? "Your language" : "Their language"}<input name="language" required maxLength={40} defaultValue={person?.language ?? "English"} /></label>
    </>
  );
}

export function readPerson(form: FormData) {
  const get = (key: string) => String(form.get(key) ?? "").trim();
  return { name: get("name"), relation: get("relation"), language: get("language") };
}
