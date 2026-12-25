"use client";
import { useEffect, useState } from "react";
import { isOpen } from "@/lib/here";

function useOpen() {
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(isOpen()), []);
  return open;
}

/** The main button: starts a family, or goes back to the one already open here. */
export function Enter() {
  const open = useOpen();
  return <a className="primary enter" href={open ? "/app" : "/start"}>{open ? "Open your family" : "Start your family"}</a>;
}

export function SignInLink() {
  return useOpen() ? null : <a className="plain signin" href="/sign-in">Sign in</a>;
}
