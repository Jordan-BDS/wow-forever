/** Même tabard que l'icône du site et du compagnon. Le nom de la guilde figure à côté. */
export function Emblem({ className = "size-10" }: { className?: string }) {
  return <img src="/favicon.svg?v=tabard" width={96} height={96} className={className} alt="" />;
}
