import { Minus, Plus } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { isValidWhatsapp, type Guest, type TransportSignup } from "@/lib/wedding";

import { Field, selectClass } from "./ui";

export type TransportInput = { guestId: string | null; partySize: number; whatsapp: string };

export function TransportForm({
  guests,
  initial,
  defaultGuestId,
  saving,
  onSubmit,
  onCancel,
}: {
  guests: Guest[];
  initial: TransportSignup | null;
  defaultGuestId: string | null;
  saving: boolean;
  onSubmit: (input: TransportInput) => void;
  onCancel: () => void;
}) {
  const [guestId, setGuestId] = useState(initial?.guest_id ?? defaultGuestId ?? "");
  const [partySize, setPartySize] = useState(initial?.party_size ?? 1);
  const [whatsapp, setWhatsapp] = useState(initial?.whatsapp ?? "");
  const [confirmed, setConfirmed] = useState(false);
  const [tried, setTried] = useState(false);
  const numberOk = isValidWhatsapp(whatsapp);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    if (!numberOk || !confirmed) return;
    onSubmit({ guestId: guestId || null, partySize, whatsapp: whatsapp.trim() });
  };

  return (
    <form onSubmit={submit} className="panel space-y-5 p-5" noValidate>
      <Field label="Who is travelling? (optional)" hint="Pick your own name from the guest list.">
        <select className={selectClass} value={guestId} onChange={(e) => setGuestId(e.target.value)}>
          <option value="">Prefer not to say</option>
          {guests.map((g) => (
            <option key={g.id} value={g.id}>
              {g.known_name}
              {g.family ? ` (${g.family})` : ""}
            </option>
          ))}
        </select>
      </Field>

      <div className="space-y-1.5">
        <p className="font-semibold" id="party-label">
          Number of people
        </p>
        <div className="flex items-center gap-3" role="group" aria-labelledby="party-label">
          <Button type="button" variant="outline" size="icon" aria-label="One fewer" disabled={partySize <= 1} onClick={() => setPartySize((n) => Math.max(1, n - 1))}>
            <Minus aria-hidden />
          </Button>
          <output className="w-12 text-center font-display text-3xl font-semibold tabular-nums" aria-live="polite">
            {partySize}
          </output>
          <Button type="button" variant="outline" size="icon" aria-label="One more" disabled={partySize >= 30} onClick={() => setPartySize((n) => Math.min(30, n + 1))}>
            <Plus aria-hidden />
          </Button>
        </div>
      </div>

      <Field label="WhatsApp number (required)" hint="Include the country code, for example +91 98470 12345.">
        <Input
          type="tel"
          inputMode="tel"
          autoComplete="tel"
          value={whatsapp}
          onChange={(e) => setWhatsapp(e.target.value)}
          aria-invalid={tried && !numberOk}
          placeholder="+91"
        />
      </Field>
      {tried && !numberOk ? (
        <p role="alert" className="font-semibold text-destructive">
          Please enter a full WhatsApp number with 8 to 15 digits.
        </p>
      ) : null}

      <label className="flex min-h-11 cursor-pointer items-start gap-3">
        <Checkbox checked={confirmed} onCheckedChange={(v) => setConfirmed(v === true)} className="mt-0.5" />
        <span>Yes, this number is correct and on WhatsApp. Updates will be sent here.</span>
      </label>
      {tried && !confirmed ? (
        <p role="alert" className="font-semibold text-destructive">
          Please tick the box to confirm the number.
        </p>
      ) : null}

      <div className="flex flex-wrap gap-2">
        <Button type="submit" size="lg" disabled={saving}>
          {saving ? "Saving" : "Confirm"}
        </Button>
        <Button type="button" variant="ghost" size="lg" onClick={onCancel} disabled={saving}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
