import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import { Shortcuts } from "./Shortcuts";
const member = vi.hoisted(() => ({ id: 8, site_role: "member" }));
vi.mock("@/auth/useCurrentUser", () => ({ useCurrentUser: () => member }));
vi.mock("@/api/prefetch", () => ({ usePrefetchPage: () => vi.fn() }));
afterEach(() => vi.unstubAllGlobals());

it("isole les raccourcis, limite les étoiles et recherche aussi dans les descriptions", () => {
  const data = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => data.set(key, value),
  });
  const mount = () =>
    render(
      <MemoryRouter>
        <Shortcuts edit />
      </MemoryRouter>,
    );
  const first = mount();
  expect(screen.queryByText("Paramètres")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Épingler Talents" }));
  fireEvent.click(screen.getByRole("button", { name: "Épingler Objets" }));
  expect(screen.getByRole("status")).toHaveTextContent("Quatre raccourcis");
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "equipement" } });
  expect(screen.getAllByRole("button")).toHaveLength(1);
  expect(screen.getByRole("button", { name: "Épingler Objets" })).toHaveAttribute("aria-pressed", "false");
  first.unmount();
  const same = mount();
  expect(screen.getByRole("button", { name: "Épingler Talents" })).toHaveAttribute("aria-pressed", "true");
  same.unmount();
  member.id = 10;
  mount();
  expect(screen.getByRole("button", { name: "Épingler Talents" })).toHaveAttribute("aria-pressed", "false");
});
