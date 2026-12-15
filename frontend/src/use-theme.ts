import { useLayoutEffect, useState, useSyncExternalStore } from "react";

const deviceTheme = matchMedia("(prefers-color-scheme: dark)");
const keys = { shop: "tori-theme", admin: "tori-admin-theme" } as const;

function subscribe(callback: () => void) {
  deviceTheme.addEventListener("change", callback);
  return () => deviceTheme.removeEventListener("change", callback);
}

function readTheme(key: string) {
  try {
    const saved = localStorage.getItem(key);
    if (saved === "dark" || saved === "light") return saved;
  } catch {
    // Keep the device setting when browser storage is unavailable.
  }
}

export function useTheme(admin: boolean) {
  const [choices, setChoices] = useState(() => ({ shop: readTheme(keys.shop), admin: readTheme(keys.admin) }));
  const deviceDark = useSyncExternalStore(subscribe, () => deviceTheme.matches);
  const area = admin ? "admin" : "shop";
  const choice = choices[area];
  const dark = choice ? choice === "dark" : deviceDark;

  useLayoutEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
  }, [dark]);

  function setDark(value: boolean) {
    const theme = value ? "dark" : "light";
    setChoices((previous) => ({ ...previous, [area]: theme }));
    try {
      localStorage.setItem(keys[area], theme);
    } catch {
      // The in-memory choice remains available until the page reloads.
    }
  }

  return { dark, setDark };
}
