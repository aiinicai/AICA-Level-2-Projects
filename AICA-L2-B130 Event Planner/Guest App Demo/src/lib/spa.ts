import { z } from "zod";

/** One spa treatment or facility, as the organiser types it. Price is free text, for example "From Rs 2,500". */
export const facilitySchema = z.object({ name: z.string(), details: z.string(), price: z.string() });
export type Facility = z.infer<typeof facilitySchema>;
export const facilitiesSchema = z.array(facilitySchema);

/** What a guest may read about the resort spa. `file_url` is a temporary signed link made on the server. */
export const spaSchema = z.object({
  intro: z.string(),
  location: z.string(),
  hours: z.string(),
  contact_name: z.string(),
  contact_phone: z.string(),
  contact_whatsapp: z.string(),
  facilities: facilitiesSchema,
  file_name: z.string(),
  file_url: z.string().nullable(),
});
export type Spa = z.infer<typeof spaSchema>;

export const EMPTY_SPA: Spa = {
  intro: "",
  location: "",
  hours: "",
  contact_name: "",
  contact_phone: "",
  contact_whatsapp: "",
  facilities: [],
  file_name: "",
  file_url: null,
};

export const SPA_LIMITS = { facilities: 30, name: 80, details: 300, price: 60 } as const;

/** True when the organiser has filled in anything a guest could use. */
export function hasSpaContent(spa: Spa): boolean {
  return Boolean(
    spa.intro.trim() ||
      spa.location.trim() ||
      spa.hours.trim() ||
      spa.contact_name.trim() ||
      spa.contact_phone.trim() ||
      spa.contact_whatsapp.trim() ||
      spa.facilities.length > 0 ||
      spa.file_url,
  );
}

/** Trims every field and drops rows with no name, so blank rows never reach guests. */
export function cleanFacilities(list: ReadonlyArray<Facility>): Facility[] {
  return list
    .map((f) => ({ name: f.name.trim(), details: f.details.trim(), price: f.price.trim() }))
    .filter((f) => f.name !== "")
    .slice(0, SPA_LIMITS.facilities);
}

function digitsOf(value: string): string {
  return value.replace(/\D/g, "");
}

/** A tap-to-call link, or an empty string when the number is too short to be real. */
export function telLink(value: string): string {
  const digits = digitsOf(value);
  if (digits.length < 6) return "";
  return `tel:${value.trim().startsWith("+") ? "+" : ""}${digits}`;
}

/** A WhatsApp chat link. WhatsApp needs the country code, so 8 to 15 digits are required. */
export function whatsappLink(value: string): string {
  const digits = digitsOf(value);
  if (digits.length < 8 || digits.length > 15) return "";
  return `https://wa.me/${digits}`;
}

/** Moves one item up (-1) or down (1). Returns the same order when the move is not possible. */
export function moveItem<T>(list: ReadonlyArray<T>, index: number, step: -1 | 1): T[] {
  const target = index + step;
  const item = list[index];
  const other = list[target];
  if (item === undefined || other === undefined) return [...list];
  return list.map((v, i) => (i === index ? other : i === target ? item : v));
}
