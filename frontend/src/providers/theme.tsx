import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import type { ThemePref } from "@/lib/types";

const KEY = "smartbell-theme";

function resolve(pref: ThemePref): "light" | "dark" | "oled" {
  if (pref === "system") {
    return window.matchMedia?.("(prefers-color-scheme: light)").matches ? "light" : "dark";
  }
  return pref;
}

function apply(pref: ThemePref) {
  const resolved = resolve(pref);
  document.documentElement.setAttribute("data-theme", resolved);
  document.documentElement.setAttribute("data-theme-pref", pref);
}

interface ThemeCtx {
  pref: ThemePref;
  setPref: (p: ThemePref) => void;
}

const Ctx = createContext<ThemeCtx>({ pref: "dark", setPref: () => {} });

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [pref, setPrefState] = useState<ThemePref>(
    () => (localStorage.getItem(KEY) as ThemePref) || "dark",
  );

  useEffect(() => {
    apply(pref);
    localStorage.setItem(KEY, pref);
  }, [pref]);

  useEffect(() => {
    if (!window.matchMedia) return;
    const mq = window.matchMedia("(prefers-color-scheme: light)");
    const onChange = () => {
      if ((localStorage.getItem(KEY) as ThemePref) === "system") apply("system");
    };
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  return <Ctx.Provider value={{ pref, setPref: setPrefState }}>{children}</Ctx.Provider>;
}

export function useTheme() {
  return useContext(Ctx);
}
