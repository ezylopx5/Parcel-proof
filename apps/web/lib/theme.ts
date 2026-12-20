/** The two looks: "normal" (orange and navy) and "winter" (night sky and snow). */
export type Theme = "normal" | "winter";

/** Where the choice is remembered on this device. */
export const THEME_KEY = "pp-theme";

type Root = { dataset: Record<string, string | undefined> };

/** Winter is the default look; only a saved "normal" choice turns it off. */
export function parseTheme(value: string | null | undefined): Theme {
  return value === "normal" ? "normal" : "winter";
}

export function toggled(theme: Theme): Theme {
  return theme === "winter" ? "normal" : "winter";
}

/** The look the page is showing now (the <html data-theme> attribute). */
export function currentTheme(root: Root): Theme {
  return root.dataset.theme === "winter" ? "winter" : "normal";
}

/** Show `theme` and remember it; a blocked storage only loses the memory, never the switch. */
export function applyTheme(theme: Theme, root: Root, storage?: Pick<Storage, "setItem"> | null): void {
  if (theme === "winter") root.dataset.theme = "winter";
  else delete root.dataset.theme;
  try {
    storage?.setItem(THEME_KEY, theme);
  } catch {
    // private mode or storage disabled: the look still changes for this visit
  }
}

/** Runs in <head> before the first paint: winter unless this device saved the normal look. */
export const THEME_SCRIPT = `(function(){var w=true;try{w=localStorage.getItem(${JSON.stringify(THEME_KEY)})!=="normal"}catch(e){}if(w)document.documentElement.dataset.theme="winter"})()`;
