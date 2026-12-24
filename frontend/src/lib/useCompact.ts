import { useSyncExternalStore } from "react";
function viewport() {
  return window.matchMedia?.("(max-width: 767px)");
}
function listen(update: () => void) {
  const media = viewport();
  media?.addEventListener("change", update);
  return () => media?.removeEventListener("change", update);
}
const compact = () => !!viewport()?.matches;
export function useCompact() {
  return useSyncExternalStore(listen, compact);
}
