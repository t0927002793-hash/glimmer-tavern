"use client";

import { useEffect, useState } from "react";

export type Persona = "male" | "female";

const KEY = "glimmer-advisor-persona";
const EVENT = "glimmer-persona-change";

export function readPersona(): Persona {
  try {
    return window.localStorage.getItem(KEY) === "female" ? "female" : "male";
  } catch {
    return "male";
  }
}

export function writePersona(persona: Persona) {
  try {
    window.localStorage.setItem(KEY, persona);
  } catch {
    /* 無痕模式等無法寫入時仍可切換 */
  }
  window.dispatchEvent(new CustomEvent<Persona>(EVENT, { detail: persona }));
}

/** 男閨密／女閨密偏好，預設男閨密，跨元件同步並記在 localStorage。 */
export function usePersona(): [Persona, (persona: Persona) => void] {
  const [persona, setPersona] = useState<Persona>("male");
  useEffect(() => {
    setPersona(readPersona());
    const onChange = (event: Event) => setPersona((event as CustomEvent<Persona>).detail);
    window.addEventListener(EVENT, onChange);
    return () => window.removeEventListener(EVENT, onChange);
  }, []);
  return [persona, writePersona];
}
