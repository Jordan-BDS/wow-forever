import { useEffect } from "react";
import { Link, Outlet, useLocation, ScrollRestoration } from "react-router";
import { useGuild } from "@/api/guild";
import { usePrefetchPage } from "@/api/prefetch";
import { useCurrentUser } from "@/auth/useCurrentUser";
import { SECTIONS, currentTab, isSectionActive } from "@/lib/navigation";
import { Emblem } from "./Emblem";
import { Footer } from "./Footer";

export function Layout() {
  const me = useCurrentUser();
  const guild = useGuild();
  const { pathname } = useLocation();
  const prefetch = usePrefetchPage();
  const title = guild.data?.name || "WoW Forever";
  useEffect(() => {
    document.title = [currentTab(pathname)?.label, title, title !== "WoW Forever" ? "WoW Forever" : null]
      .filter(Boolean)
      .join(" — ");
  }, [title, pathname]);
  // Les avatars Discord et les icônes de l’index sont externes.
  function fallbackImage(e: React.SyntheticEvent) {
    const img = e.target;
    if (
      img instanceof HTMLImageElement &&
      img.src.startsWith("https://") &&
      new URL(img.src).origin !== location.origin
    )
      img.src = "/favicon.svg?v=tabard";
  }
  return (
    <div onErrorCapture={fallbackImage} className="flex min-h-screen flex-col">
      <a className="sr-only focus:not-sr-only focus:p-3" href="#contenu">
        Aller au contenu
      </a>
      <header className="masthead">
        <div className="shell masthead-inner">
          <Link to="/" className="brand">
            <Emblem className="size-11 shrink-0" />
            <span className="min-w-0">
              <span className="block truncate font-display text-xl">{title}</span>
              <span className="block truncate text-[11px] text-muted">Par des zouaves, pour des zouaves</span>
            </span>
          </Link>
          <nav aria-label="Rubriques" className="primary-nav">
            {SECTIONS.map((section) => (
              <Link
                key={section.to}
                to={section.to}
                aria-current={isSectionActive(section, pathname) ? "page" : undefined}
                onPointerEnter={() => prefetch(section.to)}
                onFocus={() => prefetch(section.to)}
              >
                {section.label}
              </Link>
            ))}
          </nav>
          <Link
            to="/profil"
            aria-label={`Mon profil · ${me.display_name}`}
            className="profile-link"
            aria-current={pathname === "/profil" ? "page" : undefined}
          >
            <img className="portrait size-8" alt="" src={me.avatar_url} />
            <span className="truncate">{me.display_name}</span>
          </Link>
        </div>
      </header>
      <main id="contenu" className="shell min-w-0 flex-1 py-4 sm:py-6">
        <Outlet context={me} />
      </main>
      <Footer />
      <ScrollRestoration />
    </div>
  );
}
