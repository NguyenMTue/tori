import type { ReactNode } from "react";
import { InternationalizationProvider } from "@astryxdesign/core/i18n";
import vi from "@astryxdesign/core/locales/vi-VN.generated.js";
import { Theme } from "@astryxdesign/core/theme";

import type { Locale } from "./api";
import { theme } from "./theme";

/** Gives Astryx's components Tori's theme, the light or dark choice and the language of their own strings. */
export function Look({ locale, dark, children }: { locale: Locale; dark: boolean; children: ReactNode }) {
  return <InternationalizationProvider locale={locale} messages={{ vi }}>
    <Theme theme={theme} mode={dark ? "dark" : "light"}>{children}</Theme>
  </InternationalizationProvider>;
}
