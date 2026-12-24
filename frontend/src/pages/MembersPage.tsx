import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useMembers, useCharacters, useGuildAvailability, KEYS } from "@/api/hooks";
import { normalizeText } from "@/lib/search";
import { DetailButton } from "@/components/DetailButton";
import { useCompact } from "@/lib/useCompact";
import { Input } from "@/components/ui";
import { WEEKDAYS_SHORT } from "@/lib/game";
import { useState } from "react";
import { Link } from "react-router";
import { api, errorMessage, type Member, type SiteRole } from "@/api/client";
import { useCurrentUser } from "@/auth/useCurrentUser";
import { Button, Card, PageTitle, RoleBadge, Select, Spinner } from "@/components/ui";
import { formatAgo } from "@/lib/game";
import { isOfficerOrAbove, outranks, ROLE_LABELS, ROLES } from "@/lib/roles";

export function MembersPage() {
  const me = useCurrentUser();
  const members = useMembers();
  const queryClient = useQueryClient();
  const [error, setError] = useState<string | null>(null);

  const invalidate = () => queryClient.invalidateQueries({ queryKey: KEYS.members });

  const setActive = useMutation({
    mutationFn: async ({ member, active }: { member: Member; active: boolean }) => {
      const path = active ? "/api/members/{id}/reactivate/" : "/api/members/{id}/deactivate/";
      const { error } = await api.POST(path, { params: { path: { id: member.id } } });
      if (error) throw error;
    },
    onSuccess: () => {
      setError(null);
      invalidate();
    },
    onError: (e) => setError(errorMessage(e)),
  });

  const setRole = useMutation({
    mutationFn: async ({ member, role }: { member: Member; role: SiteRole }) => {
      const { error } = await api.POST("/api/members/{id}/role/", {
        params: { path: { id: member.id } },
        body: { site_role: role },
      });
      if (error) throw error;
    },
    onSuccess: () => {
      setError(null);
      invalidate();
    },
    onError: (e) => setError(errorMessage(e)),
  });

  const canManage = isOfficerOrAbove(me.site_role);
  const busy = setActive.isPending || setRole.isPending;

  const compact = useCompact();
  const characters = useCharacters();
  const availability = useGuildAvailability();
  const [query, setQuery] = useState("");
  const [id, setId] = useState<number>();
  const needle = normalizeText(query);
  const matching = new Set(
    characters.data
      ?.filter((c) => normalizeText(c.name + " " + (c.surname ?? "")).includes(needle))
      .map((c) => c.owner.id),
  );
  const visible = (members.data ?? [])
    .filter(
      (m) => matching.has(m.id) || normalizeText(m.display_name + " " + m.discord_username).includes(needle),
    )
    .sort((a, b) => a.display_name.localeCompare(b.display_name, "fr", { sensitivity: "base" }));
  const member = visible.find((m) => m.id === id) ?? visible[0];
  const isMe = member?.id === me.id;
  const manageable = member && canManage && !isMe && outranks(me.site_role, member.site_role);
  const chars = characters.data
    ?.filter((c) => c.owner.id === member?.id)
    .sort((a, b) => Number(b.is_main) - Number(a.is_main));
  const slots = availability.data?.filter((s) => s.user === member?.id);
  const details = member && (
    <Card className="space-y-4 review-detail">
      <div className="between">
        <h2>{member.display_name}</h2>{" "}
        {member.is_active ? (
          <span className="text-success">Actif</span>
        ) : (
          <span className="text-danger">
            Désactivé
            {member.deactivation_reason === "discord" && " (Discord)"}
          </span>
        )}
      </div>
      <p className="text-muted">@{member.discord_username}</p>
      {member.bio && <p className="whitespace-pre-wrap">{member.bio}</p>}
      <div>
        <h3 className="eyebrow">Personnages</h3>
        {characters.isError ? (
          "Indisponibles"
        ) : !chars ? (
          <Spinner />
        ) : !chars.length ? (
          "Aucun personnage"
        ) : (
          chars.map((c) => (
            <Link className="review-line" key={c.id} to={"/personnages/" + c.id}>
              {c.name}{" "}
              <small>
                {c.is_main ? "Principal" : "Reroll"} · niv. {c.level ?? "?"}
              </small>
            </Link>
          ))
        )}
      </div>
      <div>
        <h3 className="eyebrow">Disponibilités · Paris</h3>
        {availability.isError ? (
          "Indisponibles"
        ) : !slots ? (
          <Spinner />
        ) : (
          slots
            .map((s) => WEEKDAYS_SHORT[s.weekday] + " " + s.start_hour + "–" + s.end_hour + " h")
            .join(" · ") || "Aucun créneau renseigné"
        )}
      </div>
      <div>
        <h3 className="eyebrow">Compagnon</h3>{" "}
        {member.companion ? (
          <span className="text-success">
            Lié
            <span className="text-xs text-muted">
              {member.companion.devices > 1 ? ` · ${member.companion.devices} PC` : ""}
              {member.companion.last_seen_at
                ? ` · vu ${formatAgo(member.companion.last_seen_at)}`
                : " · jamais connecté"}
            </span>
          </span>
        ) : (
          <span className="text-muted">Non renseigné</span>
        )}
      </div>
      <div className="between">
        <Link to={"/membres/" + member.id}>Fiche complète →</Link>{" "}
        {me.site_role === "gm" && !isMe ? (
          <Select
            value={member.site_role}
            disabled={busy}
            aria-label={`Rôle de ${member.display_name}`}
            onChange={(e) => setRole.mutate({ member, role: e.target.value as SiteRole })}
          >
            {ROLES.map((role) => (
              <option key={role} value={role}>
                {ROLE_LABELS[role]}
              </option>
            ))}
          </Select>
        ) : (
          <RoleBadge role={member.site_role} />
        )}{" "}
        {manageable && (
          <Button
            variant={member.is_active ? "danger" : "ghost"}
            disabled={busy}
            onClick={() => setActive.mutate({ member, active: !member.is_active })}
          >
            {member.is_active ? "Désactiver" : "Réactiver"}
          </Button>
        )}
      </div>
      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
    </Card>
  );
  return (
    <>
      <PageTitle>Membres</PageTitle>
      <Input
        aria-label="Rechercher un membre"
        className="mb-4"
        placeholder="Compte, Discord ou personnage…"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />
      {members.isPending ? (
        <Spinner />
      ) : members.isError ? (
        <Card role="alert">Liste des membres indisponible</Card>
      ) : !member ? (
        <Card>Aucun membre trouvé.</Card>
      ) : (
        <div className="review-split">
          <div className="collection divide-y divide-border">
            {visible.map((m) => (
              <div key={m.id}>
                <DetailButton
                  active={m.id === member.id}
                  onClick={() => {
                    setError(null);
                    setId(m.id);
                  }}
                >
                  <img className="size-9 rounded-full" alt="" src={m.avatar_url} />
                  <span className="flex-1">
                    {m.display_name} {m.id === me.id && "(toi)"}
                    <small className="block text-muted">
                      {!m.is_active ? "Désactivé" : m.discord_username}
                    </small>
                  </span>
                  <RoleBadge role={m.site_role} />
                </DetailButton>
                {compact && m.id === member.id && details}
              </div>
            ))}
          </div>
          {!compact && details}
        </div>
      )}
    </>
  );
}
