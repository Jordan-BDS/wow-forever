import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { RouterProvider } from "react-router";
import "@fontsource/marcellus/400.css";
import "./index.css";
import { guildQuery } from "./api/guild";
import { prefetchPage } from "./api/prefetch";
import { meQuery } from "./auth/useMe";
import { router } from "./router";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: false, staleTime: 30_000, refetchOnWindowFocus: false },
  },
});

// Les requêtes de presque toutes les pages partent avec celle du joueur connecté, sans attendre sa réponse :
// un aller-retour de moins à l'ouverture. La page de connexion ne vérifie que la session.
void queryClient.prefetchQuery(meQuery);
if (window.location.pathname !== "/login") {
  void queryClient.prefetchQuery(guildQuery);
  prefetchPage(queryClient, window.location.pathname);
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
);
