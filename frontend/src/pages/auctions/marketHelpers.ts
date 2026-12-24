import type { AuctionRow, AuctionSort } from "@/api/auctions";
export const sorts: Record<AuctionSort, string> = {
  name: "Nom",
  price: "Prix",
  listed: "Enchères",
  up: "Fortes hausses",
  down: "Fortes baisses",
  sold: "Enchères parties",
  posted: "Enchères arrivées",
};

export function crossed(row: AuctionRow) {
  if (row.gone || row.price == null) return "";
  if (row.buy_price != null && row.price <= row.buy_price) return "Achat";
  if (row.sell_price != null && row.price >= row.sell_price) return "Vente";
  return "";
}
