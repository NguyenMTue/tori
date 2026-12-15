// Set the initial theme before the application and its styles render.
(() => {
  const admin = /^\/admin(?:\/|$)/i.test(location.pathname);
  const key = admin ? "tori-admin-theme" : "tori-theme";
  let saved;
  try {
    saved = localStorage.getItem(key);
  } catch {
    // The device setting still applies when browser storage is unavailable.
  }
  document.documentElement.dataset.theme = saved === "dark" || saved !== "light" &&
    matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
})();
