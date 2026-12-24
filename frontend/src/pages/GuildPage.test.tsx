import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import { GuildPage } from "./GuildPage";

const { patch, get } = vi.hoisted(() => ({ patch: vi.fn(), get: vi.fn() }));
vi.mock("@/auth/useCurrentUser", () => ({ useCurrentUser: () => ({ site_role: "gm" }) }));
vi.mock("@/api/client", () => ({ api: { GET: get, PATCH: patch } }));
vi.mock("@/api/prefetch", () => ({ usePrefetchPage: () => vi.fn() }));

it("ne vérifie que les réglages enregistrés et ne renvoie pas les identifiants inchangés", async () => {
  const guild = {
    name: "Guilde",
    discord_allowed_role_ids: "valeur existante",
    discord_client_secret_set: true,
  };
  get.mockResolvedValue({ data: guild });
  patch.mockResolvedValue({ data: { ...guild, discord_agenda_channel_id: "987" } });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={["/guilde"]}>
        <GuildPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  const check = await screen.findByRole("button", { name: /Vérifier le serveur/ });
  expect(check).toBeEnabled();
  const channel = screen.getAllByPlaceholderText(/ID du salon/)[0];
  fireEvent.change(channel, { target: { value: "987" } });
  expect(check).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Jeu" }));
  fireEvent.click(screen.getByRole("button", { name: "Enregistrer les modifications" }));
  expect(await screen.findByText("Paramètres enregistrés.")).toBeVisible();
  expect(patch).toHaveBeenCalledWith("/api/guild/", { body: { discord_agenda_channel_id: "987" } });
  fireEvent.click(screen.getByRole("button", { name: "Salons" }));
  expect(screen.getByRole("button", { name: /Vérifier le serveur/ })).toBeEnabled();
});
