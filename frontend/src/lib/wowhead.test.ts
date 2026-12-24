import { renderHook } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { useWowheadTooltips } from "./wowhead";

const loader = () => document.querySelector<HTMLScriptElement>("script[data-wowhead-loader]");

afterEach(() => {
  vi.useRealTimers();
  loader()?.remove();
  delete window.$WowheadPower;
});

it("partage le script des infobulles et relit les liens après son chargement", () => {
  vi.useFakeTimers();
  expect(loader()).toBeNull();
  renderHook(() => useWowheadTooltips([]));
  renderHook(() => useWowheadTooltips([]));
  vi.runAllTimers();
  expect(document.querySelectorAll("script[data-wowhead-loader]")).toHaveLength(1);

  const refreshLinks = vi.fn();
  window.$WowheadPower = { refreshLinks };
  loader()!.dispatchEvent(new Event("load"));
  expect(refreshLinks).toHaveBeenCalledOnce();
});

it("annule le chargement si on quitte la page et réessaie après une erreur", () => {
  vi.useFakeTimers();
  renderHook(() => useWowheadTooltips([])).unmount();
  vi.runAllTimers();
  expect(loader()).toBeNull();

  renderHook(() => useWowheadTooltips([]));
  vi.runAllTimers();
  loader()!.dispatchEvent(new Event("error"));
  expect(loader()).toBeNull();

  renderHook(() => useWowheadTooltips([]));
  vi.runAllTimers();
  expect(loader()).not.toBeNull();
});
