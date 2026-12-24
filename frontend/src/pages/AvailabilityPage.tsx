import { Link } from "react-router";
import { useGuildAvailability, useMembers } from "@/api/hooks";
import { AvailabilityGrid } from "@/components/AvailabilityGrid";
import { Card, PageTitle, PageSkeleton } from "@/components/ui";
import { namesByCell } from "@/lib/availability";

export function AvailabilityPage() {
  const availability = useGuildAvailability();
  const members = useMembers();
  if (availability.isPending || members.isPending) return <PageSkeleton />;

  const slots = availability.data ?? [];
  const contributors = new Set(slots.map((s) => s.user)).size;
  const activeMembers = (members.data ?? []).filter((m) => m.is_active).length;

  return (
    <>
      <PageTitle
        actions={
          <Link to="/profil" className="action action-ghost">
            Renseigner les miennes
          </Link>
        }
      >
        Disponibilités de la guilde
      </PageTitle>
      <Card>
        <p className="mb-3 text-sm text-muted">
          {contributors} membre{contributors > 1 && "s"} sur {activeMembers}{" "}
          {contributors === 1 ? "a renseigné ses créneaux." : "ont renseigné leurs créneaux."}
          Choisis un créneau pour voir les membres disponibles.
        </p>
        <AvailabilityGrid mode="heatmap" names={namesByCell(slots)} total={Math.max(contributors, 1)} />
      </Card>
    </>
  );
}
