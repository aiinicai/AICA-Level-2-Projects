/** Multi-vertical Samlaun catalog helpers (Resort · Restaurant · Holiday Home · Banquet · UK products). */

export const BUSINESS_LINES = [
  "Resort",
  "Restaurant",
  "Holiday Home",
  "Banquet",
  "Uttarakhand Products",
] as const;

export const MENU_CATEGORIES = [
  "Breakfast",
  "Starters – Veg",
  "Starters – Non-Veg",
  "Tandoor Se",
  "Soups",
  "Main Course – Veg",
  "Main Course – Non-Veg",
  "Breads & Rice",
  "Burger, Pizza & Pasta",
  "Rolls",
  "Mocktails",
  "Shakes & Beverages",
  "Desserts",
  "Resort Stay",
  "Holiday Home",
  "Banquet",
  "Uttarakhand Products",
] as const;

export const GUEST_STATUSES = [
  { value: "In-House", label: "In-house (Resort / Holiday Home)" },
  { value: "Walk-in", label: "Restaurant walk-in" },
  { value: "Banquet", label: "Banquet booking" },
  { value: "Product", label: "Product / farm sale" },
  { value: "Checked-out", label: "Checked out" },
] as const;

export function parseList(raw: string | undefined | null): string[] {
  return (raw || "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}
