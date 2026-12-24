import clsx from "clsx";
import hunter from "@/assets/portraits/hunter.svg";
import mage from "@/assets/portraits/mage.svg";
import paladin from "@/assets/portraits/paladin.svg";
import priest from "@/assets/portraits/priest.svg";
import warrior from "@/assets/portraits/warrior.svg";

// Portraits illustrés par classe. Les avatars Discord restent réservés aux comptes.
const portraits: Record<string, string> = {
  hunter,
  mage,
  paladin,
  priest,
  warrior,
  druid: hunter,
  rogue: mage,
  warlock: priest,
  shaman: warrior,
};

export function Portrait({ slug, className }: { slug?: string; className?: string }) {
  return (
    <img
      alt=""
      loading="lazy"
      className={clsx("portrait", className)}
      src={portraits[slug ?? ""] ?? mage}
      width={48}
      height={48}
    />
  );
}
