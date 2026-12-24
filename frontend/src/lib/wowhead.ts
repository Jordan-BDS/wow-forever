import { useEffect } from "react";

/** Domaine Wowhead des infobulles : le jeu Forever, en français (le script tooltips.js le reconnaît). */
export const WOWHEAD_DOMAIN = "fr.forever";
/** Base des liens vers les fiches Wowhead. */
export const WOWHEAD_URL = "https://www.wowhead.com/forever/fr";

export const QUALITY_COLOR: Record<number, string> = {
  0: "#9d9d9d",
  1: "#ffffff",
  2: "#1eff00",
  3: "#0070dd",
  4: "#a335ee",
  5: "#ff8000",
};

declare global {
  interface Window {
    $WowheadPower?: { refreshLinks: () => void };
  }
}

function refreshTooltips() {
  if (window.$WowheadPower) {
    window.$WowheadPower.refreshLinks();
    return;
  }
  // Plusieurs panneaux peuvent demander le script. Une erreur autorise un nouvel essai.
  if (document.querySelector("script[data-wowhead-loader]")) return;
  const script = document.createElement("script");
  script.dataset.wowheadLoader = "true";
  script.async = true;
  script.src = "https://wow.zamimg.com/js/tooltips.js";
  script.onload = () => window.$WowheadPower?.refreshLinks();
  script.onerror = () => script.remove();
  document.head.appendChild(script);
}

/** Charge Wowhead uniquement sur les pages qui affichent des infobulles. */
export function useWowheadTooltips(deps: unknown[]) {
  useEffect(() => {
    const id = window.setTimeout(refreshTooltips, 50);
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
}
