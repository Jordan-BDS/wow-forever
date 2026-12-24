import { Link } from "react-router";
import { PageTitle } from "@/components/ui";
import { Shortcuts } from "@/components/Shortcuts";
export function MorePage() {
  return (
    <>
      <PageTitle actions={<Link to="/profil">Mon profil →</Link>}>Tous les outils</PageTitle>
      <Shortcuts edit />
    </>
  );
}
