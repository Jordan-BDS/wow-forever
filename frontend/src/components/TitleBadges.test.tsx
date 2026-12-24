import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import type { WeeklyTitle } from "@/api/sync";
import { TitleCards } from "./TitleBadges";

const keys = ["gathering", "bg", "boss", "kills", "shame", "crafting", "quests", "fishing", "bounty"];
function winner(key: string, id: number): WeeklyTitle {
  return {
    key,
    label: "Titre " + key,
    week_start: "2026-12-14",
    value: id + 1,
    user: { id, display_name: "Membre " + id },
    character: { id: id + 20, player_class: "mage", color: "#3fc7eb", name: "Mage " + id, surname: "Azur" },
  };
}

it("shows all nine member titles in the same order regardless of the response order", () => {
  const titles = keys.map(winner);
  const { rerender } = render(
    <MemoryRouter>
      <TitleCards titles={titles} />
    </MemoryRouter>,
  );
  const cards = screen.getAllByRole("listitem");
  expect(cards).toHaveLength(9);
  expect(screen.getAllByRole("link")).toHaveLength(18);
  expect(screen.getByText("Titre boss").closest("a")).toHaveAttribute(
    "href",
    "/classements?periode=awards&categorie=boss_kills",
  );
  expect(screen.getByText("9 points de prime")).toBeVisible();
  expect(screen.getAllByText(/^Mage \d Azur$/)).toHaveLength(9);
  expect(screen.getByText("Mage 8 Azur")).toHaveStyle({ color: "#3fc7eb" });
  expect(screen.getByRole("link", { name: "Mage 8 Azur" })).toHaveTextContent("Mage 8 Azur");
  expect(screen.queryByText("Membre 8")).toBeNull();
  const labels = cards.map((card) => within(card).getByText(/^Titre /).textContent);
  rerender(
    <MemoryRouter>
      <TitleCards titles={[...titles].reverse()} showMembers />
    </MemoryRouter>,
  );
  expect(screen.getAllByText(/^Titre /).map((label) => label.textContent)).toEqual(labels);
  expect(screen.getByRole("link", { name: "Membre 8" })).toHaveAttribute("href", "/membres/8");
  expect(screen.getByRole("link", { name: "Mage 8 Azur" })).toHaveAttribute("href", "/personnages/28");
});

it("keeps the slot of a missing award and links an award without a character to its member", () => {
  const titles = keys.filter((key) => key !== "fishing").map(winner);
  titles[0].character = null;
  titles[1].character!.surname = "";
  render(
    <MemoryRouter>
      <TitleCards titles={[...titles, winner("wanted", 42)]} />
    </MemoryRouter>,
  );
  expect(screen.getAllByRole("listitem")).toHaveLength(9);
  expect(screen.getByText("Nat Pagle").closest("li")).toHaveTextContent("Non attribué");
  expect(screen.queryByText("Titre wanted")).toBeNull();
  expect(screen.getByRole("link", { name: "Membre 0" })).toHaveAttribute("href", "/membres/0");
  expect(screen.getByRole("link", { name: "Mage 1" })).toHaveTextContent(/^Mage 1$/);
});
