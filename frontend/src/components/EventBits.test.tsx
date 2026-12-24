import { render, screen } from "@testing-library/react";
import type { GuildEvent } from "@/api/client";
import { confirmedLabel, eventDay } from "@/lib/events";
import { SignupBadge, RoleSummary } from "./EventBits";

describe("présences et placement", () => {
  const event = {
    effective_status: "planned",
    signups_open: true,
    confirmed: { tank: 2, heal: 3, dps: 6 },
    candidates: { tank: 3, heal: 4, dps: 9 },
    max_size: 20,
    need_tanks: 3,
    need_heals: 4,
  } as GuildEvent;
  it("compte les confirmés et respecte l’absence de quota", () => {
    expect(confirmedLabel(event)).toBe("11 / 20 confirmés");
    expect(confirmedLabel({ ...event, max_size: null })).toBe("11 confirmés");
    render(<RoleSummary event={event} expanded />);
    expect(screen.getByText("2 / 3")).toBeInTheDocument();
    expect(screen.getByText("6")).toBeInTheDocument();
  });
  it.each([
    ["absent", "unplaced", "Absent"],
    ["present", "confirmed", "Confirmé"],
    ["present", "bench", "Présent · banc"],
    ["present", "unplaced", "Présent · non placé"],
    ["late", "confirmed", "En retard · confirmé"],
  ])("distingue %s et %s", (status, placement, label) => {
    render(<SignupBadge event={{ ...event, my_signup: { status, placement } } as GuildEvent} />);
    expect(screen.getByText(label)).toBeInTheDocument();
  });
  it("ne sollicite aucune réponse après clôture", () => {
    render(<SignupBadge event={{ ...event, signups_open: false }} />);
    expect(screen.getByText("Inscriptions closes")).toBeInTheDocument();
  });
  it("respecte le changement de date à Paris", () => {
    const now = new Date("2027-01-13T19:00:00Z");
    expect(eventDay("2027-01-13T20:30:00Z", now)).toBe("Ce soir");
    expect(eventDay("2027-01-13T23:15:00Z", now)).toContain("14");
  });
});
