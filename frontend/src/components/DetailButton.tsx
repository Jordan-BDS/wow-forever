import { useLayoutEffect, useRef, type ReactNode } from "react";

/** Sur mobile, la fermeture de la fiche précédente peut déplacer la nouvelle ligne hors écran. */
export function DetailButton({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  const button = useRef<HTMLButtonElement>(null);
  useLayoutEffect(() => {
    const el = button.current;
    if (!active || !el || document.activeElement !== el || !window.matchMedia?.("(max-width: 767px)").matches)
      return;
    const rect = el.getBoundingClientRect();
    if (rect.top < 0 || rect.bottom > window.innerHeight - 120) el.scrollIntoView({ block: "start" });
  }, [active]);
  return (
    <button
      type="button"
      ref={button}
      className="review-line w-full text-left hover:bg-surface-2"
      aria-pressed={active}
      onClick={onClick}
    >
      {children}
    </button>
  );
}
