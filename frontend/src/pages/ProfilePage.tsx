import { Link, useNavigate, useSearchParams } from "react-router";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { api, errorMessage, type Member } from "@/api/client";
import { KEYS, useInvalidate } from "@/api/hooks";
import { useCurrentUser } from "@/auth/useCurrentUser";
import { ME_KEY, useLogout } from "@/auth/useMe";

import { PendingCharactersCard, SyncJourney } from "@/components/GameSync";
import { Button, Card, Field, Input, PageTitle, RoleBadge } from "@/components/ui";

type DmKind = "placement" | "reminder" | "craft" | "auction";

const DM_KINDS: { key: DmKind; label: string; help: string }[] = [
  { key: "placement", label: "Placement dans un événement", help: "Confirmé ou sur le banc." },
  { key: "reminder", label: "Rappel personnel avant un événement", help: "Quand tu es confirmé." },
  { key: "craft", label: "Demandes de craft", help: "Quand une demande te vise ou avance." },
  {
    key: "auction",
    label: "Alertes de prix de l'hôtel des ventes",
    help: "Quand un objet suivi passe ton prix d'achat ou de vente.",
  },
];

export function ProfilePage() {
  const me = useCurrentUser();
  const [params] = useSearchParams();
  const discord = params.get("vue") === "discord";
  const logout = useLogout();
  const navigate = useNavigate();

  return (
    <>
      <PageTitle
        actions={
          <div className="flex items-center flex-wrap gap-3">
            <Link to="/personnages" className="text-sm">
              Mes personnages
            </Link>
            <Button
              variant="ghost"
              disabled={logout.isPending}
              onClick={() => logout.mutate(undefined, { onSettled: () => navigate("/login") })}
            >
              Déconnexion
            </Button>
          </div>
        }
      >
        Mon profil
      </PageTitle>
      <Card className="mb-5 flex flex-wrap gap-4 items-center">
        <img className="portrait size-12" src={me.avatar_url} alt="" />
        <h2 className="text-2xl">{me.display_name}</h2>
        <RoleBadge role={me.site_role} />
      </Card>
      <nav className="choices mb-5">
        <Link className="option" aria-current={!discord ? "page" : undefined} to="/profil">
          Synchronisation
        </Link>
        <Link className="option" aria-current={discord ? "page" : undefined} to="?vue=discord">
          Discord
        </Link>
        <Link className="option" to="/disponibilites?vue=moi">
          Disponibilités
        </Link>
      </nav>
      {discord ? (
        <div className="review-split">
          <Card>
            <DmPreferences me={me} />
          </Card>
          <Card className="space-y-3">
            <h2>Alertes de prix</h2>
            <p>
              {me.dm_enabled !== false && !me.dm_muted_kinds.includes("auction")
                ? "MP autorisés"
                : "MP désactivés"}{" "}
              · Les seuils restent accessibles sur le site.
            </p>
            <Link to="/hv?vue=suivi">Ouvrir mon suivi →</Link>
          </Card>
        </div>
      ) : (
        <div className="space-y-5">
          <SyncJourney />
          <PendingCharactersCard />
          <Card>
            <ProfileForm key={me.id} initialName={me.display_name} initialBio={me.bio ?? ""} />
          </Card>
        </div>
      )}
    </>
  );
}

function ProfileForm({ initialName, initialBio }: { initialName: string; initialBio: string }) {
  const invalidate = useInvalidate();
  const [displayName, setDisplayName] = useState(initialName);
  const [bio, setBio] = useState(initialBio);
  const [message, setMessage] = useState<string | null>(null);

  const save = useMutation({
    mutationFn: async () => {
      const { error } = await api.PATCH("/api/auth/me/", { body: { display_name: displayName.trim(), bio } });
      if (error) throw error;
    },
    onSuccess: async () => {
      await invalidate(ME_KEY, KEYS.members, KEYS.characters);
      setMessage("Profil enregistré.");
    },
    onError: (e) => setMessage(errorMessage(e)),
  });

  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <h2 className="font-display text-lg">Identité</h2>
      <Field label="Nom affiché">
        <Input
          value={displayName}
          minLength={2}
          maxLength={64}
          onChange={(e) => setDisplayName(e.target.value)}
        />
      </Field>
      <Field label="Bio">
        <textarea
          value={bio}
          rows={4}
          onChange={(e) => setBio(e.target.value)}
          className="w-full rounded-md border border-border bg-bg px-3 py-2 text-sm focus:border-gold focus:outline-none"
        />
      </Field>
      <div className="flex items-center gap-3">
        <Button type="submit" disabled={save.isPending}>
          Enregistrer
        </Button>
        {message && <span className="text-sm text-muted">{message}</span>}
      </div>
    </form>
  );
}

function DmPreferences({ me }: { me: Member }) {
  const invalidate = useInvalidate();
  const [enabled, setEnabled] = useState(me.dm_enabled ?? true);
  const [muted, setMuted] = useState<DmKind[]>(me.dm_muted_kinds as DmKind[]);
  const [message, setMessage] = useState<string | null>(null);

  const save = useMutation({
    mutationFn: async (body: { dm_enabled: boolean; dm_muted_kinds: DmKind[] }) => {
      const { error } = await api.PATCH("/api/auth/me/", { body });
      if (error) throw error;
    },
    onSuccess: async () => {
      await invalidate(ME_KEY);
      setMessage("Préférences enregistrées.");
    },
    onError: (e) => {
      setEnabled(me.dm_enabled ?? true);
      setMuted(me.dm_muted_kinds as DmKind[]);
      setMessage(errorMessage(e));
    },
  });

  const apply = (nextEnabled: boolean, nextMuted: DmKind[]) => {
    setEnabled(nextEnabled);
    setMuted(nextMuted);
    setMessage(null);
    save.mutate({ dm_enabled: nextEnabled, dm_muted_kinds: nextMuted });
  };

  return (
    <div className="space-y-3">
      <div>
        <h2 className="font-display text-lg">Messages privés du bot</h2>
        <p className="text-xs text-muted">
          Le bot Discord de la guilde peut t'écrire en MP. Tu choisis quoi.
        </p>
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          disabled={save.isPending}
          checked={enabled}
          onChange={(e) => apply(e.target.checked, muted)}
          className="accent-gold"
        />
        Accepter les messages privés
      </label>
      <ul className={enabled ? "space-y-2" : "space-y-2 opacity-50"}>
        {DM_KINDS.map((kind) => (
          <li key={kind.key}>
            <label className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                disabled={!enabled || save.isPending}
                checked={!muted.includes(kind.key)}
                onChange={(e) =>
                  apply(
                    enabled,
                    e.target.checked ? muted.filter((k) => k !== kind.key) : [...muted, kind.key],
                  )
                }
                className="mt-0.5 accent-gold"
              />
              <span>
                {kind.label}
                <span className="block text-xs text-muted">{kind.help}</span>
              </span>
            </label>
          </li>
        ))}
      </ul>
      {message && <p className="text-xs text-muted">{message}</p>}
    </div>
  );
}
