const clock = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Europe/Paris",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});
export function parisInput(date: string | Date) {
  return clock.format(new Date(date)).replace(" ", "T");
}
// Interpret wall-clock values in Paris regardless of the browser timezone.
export function parisISO(wall: string) {
  const ms = Date.parse(wall + "Z");
  if (!Number.isFinite(ms)) return null;
  for (const offset of [2, 1]) {
    const candidate = new Date(ms - offset * 3600000);
    if (parisInput(candidate) === wall) return candidate.toISOString();
  }
  return null;
}
export function nextSlot(weekday: number, hour: number, now = new Date()) {
  const day = new Date(parisInput(now).slice(0, 10) + "T00:00Z");
  day.setUTCDate(day.getUTCDate() + ((weekday + 8 - day.getUTCDay()) % 7));
  day.setUTCHours(hour);
  if (day.toISOString().slice(0, 16) <= parisInput(now)) day.setUTCDate(day.getUTCDate() + 7);
  return day.toISOString().slice(0, 16);
}
