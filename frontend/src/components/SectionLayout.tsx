import { Link, useLocation } from "react-router";
import { usePrefetchPage } from "@/api/prefetch";
import { useCurrentUser } from "@/auth/useCurrentUser";
import { SECTIONS, currentTab, isSectionActive, visibleTabs } from "@/lib/navigation";
import { Icon } from "./Icon";

/** Titre et sous-navigation partagés par les pages de la rubrique. */
export function SectionLayout({
  children,
  actions,
  showTabs = true,
}: {
  children: React.ReactNode;
  actions?: React.ReactNode;
  showTabs?: boolean;
}) {
  const { pathname } = useLocation();
  const me = useCurrentUser();
  const prefetch = usePrefetchPage();
  const section = SECTIONS.find((s) => isSectionActive(s, pathname));
  const current = currentTab(pathname);
  const tabs =
    section && pathname !== "/plus" && pathname !== "/primes/nouvelle"
      ? visibleTabs(section, me.site_role)
      : [];
  return (
    <div className="mb-5 grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="page-title">
          {current && !/^\/(personnages|membres)\/\d+$/.test(pathname) && (
            <Icon name={current.icon} className="shrink-0 text-gold" size={23} />
          )}
          <span className="min-w-0">{children}</span>
        </h1>
        {actions}
      </div>
      {showTabs && tabs.length > 0 && (
        <nav className="flex flex-wrap gap-1.5" aria-label={section?.label}>
          {tabs.map((t) => (
            <Link
              key={t.to}
              className="option"
              aria-current={current?.to === t.to ? "page" : undefined}
              to={t.to}
              onPointerEnter={() => prefetch(t.to)}
              onFocus={() => prefetch(t.to)}
            >
              {t.label}
            </Link>
          ))}
        </nav>
      )}
    </div>
  );
}
