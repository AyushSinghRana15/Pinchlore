"use client";
import { useEffect, useState } from "react";
import { isOpen } from "@/lib/here";

/** The main button: starts a family, or goes back to the one already open here. */
export function Enter() {
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(isOpen()), []);
  return <a className="primary enter" href={open ? "/app" : "/start"}>{open ? "Open your family" : "Start your family"}</a>;
}
