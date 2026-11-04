// The theme the app showed last in this browser (app/theme.ts keeps it). The pages outside the app, the islands and
// the error and maintenance pages, start in it, so that they look like the app one left; they know no account. Without
// a choice, without storage, or when Django named the account's theme, the page stays as it is.
export const LAST_THEME = "aquarium.theme";

export function showLastTheme(root: HTMLElement = document.documentElement): void {
  let theme: string | null;
  try {
    theme = localStorage.getItem(LAST_THEME);
  } catch {
    return; // storage blocked
  }
  if ((theme === "light" || theme === "dark") && root.dataset.bsTheme === undefined) {
    root.dataset.bsTheme = theme;
  }
}
