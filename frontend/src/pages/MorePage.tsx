import { Link } from "react-router";
import { usePrefetchPage } from "@/api/prefetch";
import { PageTitle } from "@/components/ui";
import { Icon } from "@/components/Icon";
import { SHORTCUTS } from "@/lib/navigation";

export function MorePage() {
  const prefetch = usePrefetchPage();
  return (
    <>
      <PageTitle>Plus</PageTitle>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {SHORTCUTS.map(([page, help]) => (
          <Link
            key={page.to}
            to={page.to}
            onFocus={() => prefetch(page.to)}
            onPointerEnter={() => prefetch(page.to)}
            className="panel clickable grid content-center gap-2 p-5 text-text"
          >
            <h2 className="flex items-center gap-3 text-xl">
              <Icon name={page.icon} className="text-gold" />
              {page.label}
            </h2>
            <p className="text-sm text-muted">{help}</p>
          </Link>
        ))}
      </div>
    </>
  );
}
