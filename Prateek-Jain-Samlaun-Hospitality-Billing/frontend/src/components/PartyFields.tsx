import { useEffect, useRef } from "react";
import { digitsOnly, lookupGuestByPhone } from "@/lib/guests";

type Props = {
  mobile: string;
  guestName: string;
  guestId?: string;
  tableNo?: string;
  onMobile: (v: string) => void;
  onGuestName: (v: string) => void;
  onGuestId?: (id: string) => void;
  onTableNo?: (v: string) => void;
  /** compact = single header row style (busy-hdr cells) */
  layout?: "hdr" | "stack";
  namePlaceholder?: string;
  phonePlaceholder?: string;
  autoFocusPhone?: boolean;
  showTable?: boolean;
  /** When true, phone/name/table stay fixed (e.g. same table already has guest). */
  lockParty?: boolean;
};

/**
 * Phone first → auto-fills party name when number already in Guest Details.
 */
export function PartyFields({
  mobile,
  guestName,
  tableNo = "",
  onMobile,
  onGuestName,
  onGuestId,
  onTableNo,
  layout = "hdr",
  namePlaceholder = "Guest name",
  phonePlaceholder = "Phone first — name autofills if known",
  autoFocusPhone,
  showTable = true,
  lockParty = false,
}: Props) {
  const timer = useRef<number | null>(null);
  const phoneRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (autoFocusPhone && !lockParty) {
      setTimeout(() => phoneRef.current?.focus(), 40);
    }
  }, [autoFocusPhone, lockParty]);

  function onPhoneChange(value: string) {
    onMobile(value);
    if (timer.current) window.clearTimeout(timer.current);
    const digits = digitsOnly(value);
    if (digits.length < 8) return;
    timer.current = window.setTimeout(async () => {
      const g = await lookupGuestByPhone(digits);
      if (g) {
        onGuestName(g["Guest Name"] || "");
        onGuestId?.(g["Guest ID"] || "");
      }
    }, 160);
  }

  const tableCell =
    showTable && onTableNo ? (
      <>
        <th>Table</th>
        <td>
          <input
            className="fld"
            placeholder="Table No"
            value={tableNo}
            readOnly={lockParty}
            onChange={(e) => onTableNo(e.target.value)}
          />
        </td>
      </>
    ) : null;

  if (layout === "stack") {
    return (
      <table className="busy-hdr">
        <tbody>
          <tr>
            <th>Phone</th>
            <td>
              <input
                ref={phoneRef}
                className="fld"
                placeholder={lockParty ? "Saved for this table" : phonePlaceholder}
                value={mobile}
                readOnly={lockParty}
                onChange={(e) => onPhoneChange(e.target.value)}
              />
            </td>
          </tr>
          <tr>
            <th>Party</th>
            <td>
              <input
                className="fld"
                placeholder={namePlaceholder}
                value={guestName}
                readOnly={lockParty}
                onChange={(e) => {
                  onGuestName(e.target.value);
                  onGuestId?.("");
                }}
              />
            </td>
          </tr>
          {showTable && onTableNo && (
            <tr>
              <th>Table</th>
              <td>
                <input
                  className="fld"
                  placeholder="Table No"
                  value={tableNo}
                  readOnly={lockParty}
                  onChange={(e) => onTableNo(e.target.value)}
                />
              </td>
            </tr>
          )}
        </tbody>
      </table>
    );
  }

  return (
    <>
      <tr>
        <th>Phone</th>
        <td>
          <input
            ref={phoneRef}
            className="fld"
            placeholder={lockParty ? "Saved for this table" : phonePlaceholder}
            value={mobile}
            readOnly={lockParty}
            onChange={(e) => onPhoneChange(e.target.value)}
          />
        </td>
        <th>Party</th>
        <td>
          <input
            className="fld"
            placeholder={namePlaceholder}
            value={guestName}
            readOnly={lockParty}
            onChange={(e) => {
              onGuestName(e.target.value);
              onGuestId?.("");
            }}
          />
        </td>
      </tr>
      {tableCell ? <tr>{tableCell}</tr> : null}
    </>
  );
}
