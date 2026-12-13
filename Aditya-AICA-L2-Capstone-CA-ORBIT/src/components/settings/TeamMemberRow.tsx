"use client";

import { useState } from "react";
import { Badge } from "@/components/ui/Badge";
import { EditUserForm } from "@/components/settings/EditUserForm";
import { ToggleActiveButton } from "@/components/settings/ToggleActiveButton";

export function TeamMemberRow({
  member,
  isSelf,
  canManage,
}: {
  member: { id: string; name: string; email: string; role: string; active: boolean };
  isSelf: boolean;
  canManage: boolean;
}) {
  const [editing, setEditing] = useState(false);

  if (editing) {
    return (
      <tr>
        <td colSpan={5} className="px-4 py-2.5">
          <EditUserForm user={member} onDone={() => setEditing(false)} />
        </td>
      </tr>
    );
  }

  return (
    <tr>
      <td className="px-4 py-2.5 font-medium text-(--color-text)">{member.name}</td>
      <td className="px-4 py-2.5 text-(--color-text-muted)">{member.email}</td>
      <td className="px-4 py-2.5">
        <Badge tone="neutral">{member.role}</Badge>
      </td>
      <td className="px-4 py-2.5">
        <Badge tone={member.active ? "success" : "danger"}>{member.active ? "Active" : "Inactive"}</Badge>
      </td>
      {canManage && (
        <td className="px-4 py-2.5">
          <div className="flex items-center gap-3">
            <button onClick={() => setEditing(true)} className="text-xs font-medium text-navy-700 hover:underline">
              Edit
            </button>
            <ToggleActiveButton userId={member.id} active={member.active} isSelf={isSelf} />
          </div>
        </td>
      )}
    </tr>
  );
}
