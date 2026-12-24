import { pageLoaders, type PageLoader } from "./pageLoaders";
import { createBrowserRouter } from "react-router";
import { RequireAuth } from "./auth/RequireAuth";
import { Layout } from "./components/Layout";
import { PageSpinner } from "./components/ui";
import { HomePage } from "./pages/HomePage";
import { LoginPage } from "./pages/LoginPage";

const RELOADED = "wfg:page-reload";

/** `lazy` d'une route. Si le fichier de la page a disparu (le site a été redéployé depuis l'ouverture de
 * l'onglet), la page est rechargée une fois pour prendre la nouvelle version. */
function page(load: PageLoader) {
  return async () => {
    try {
      return { Component: await load() };
    } catch (error) {
      let last = 0;
      try {
        last = Number(sessionStorage.getItem(RELOADED)) || 0;
        if (Date.now() - last > 60_000) sessionStorage.setItem(RELOADED, String(Date.now()));
      } catch {
        throw error;
      }
      if (Date.now() - last <= 60_000) throw error;
      window.location.reload();
      return new Promise<never>(() => {});
    }
  };
}

export const router = createBrowserRouter([
  { path: "/login", Component: LoginPage },
  {
    path: "/",
    Component: RequireAuth,
    HydrateFallback: PageSpinner,
    children: [
      {
        Component: Layout,
        children: [
          { index: true, Component: HomePage },
          ...Object.entries(pageLoaders).map(([path, load]) => ({ path, lazy: page(load) })),
        ],
      },
    ],
  },
]);
