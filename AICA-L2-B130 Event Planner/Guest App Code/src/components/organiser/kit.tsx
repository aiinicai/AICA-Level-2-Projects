import { Trash2 } from "lucide-react";
import type { FormEvent, ReactNode } from "react";

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { supabase } from "@/integrations/supabase/client";
import { must, useSave } from "@/lib/organiser";
import type { InfoItem } from "@/lib/wedding";

export function FormDialog({
  open,
  onOpenChange,
  title,
  description,
  saving,
  submitLabel = "Save",
  onSubmit,
  children,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  saving: boolean;
  submitLabel?: string;
  onSubmit: () => void;
  children: ReactNode;
}) {
  const submit = (e: FormEvent) => {
    e.preventDefault();
    e.stopPropagation();
    onSubmit();
  };
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle className="pr-10 font-display text-2xl">{title}</DialogTitle>
          <DialogDescription className={description ? "text-base" : "sr-only"}>
            {description ?? title}
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={submit} className="space-y-4">
          {children}
          <div className="flex flex-wrap justify-end gap-2 pt-2">
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)} disabled={saving}>
              Cancel
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? "Saving" : submitLabel}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}

export function ConfirmButton({
  label,
  title,
  description,
  confirmLabel,
  onConfirm,
  trigger,
}: {
  label: string;
  title: string;
  description: string;
  confirmLabel: string;
  onConfirm: () => void;
  trigger?: ReactNode;
}) {
  return (
    <AlertDialog>
      <AlertDialogTrigger asChild>
        {trigger ?? (
          <Button variant="ghost" size="icon" aria-label={label} className="text-destructive">
            <Trash2 aria-hidden />
          </Button>
        )}
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle className="font-display text-2xl">{title}</AlertDialogTitle>
          <AlertDialogDescription className="text-base">{description}</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter className="gap-2">
          <AlertDialogCancel className="h-12 rounded-xl text-base">Cancel</AlertDialogCancel>
          <AlertDialogAction
            className="h-12 rounded-xl bg-destructive text-base text-destructive-foreground hover:bg-destructive/90"
            onClick={onConfirm}
          >
            {confirmLabel}
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}

export function SampleTag() {
  return (
    <span className="rounded-full bg-gold px-2 py-0.5 text-xs font-bold text-gold-foreground">sample</span>
  );
}

/** Rows of two text boxes, used for help desk numbers, lists and FAQs. */
export function ItemsEditor({
  items,
  onChange,
  labelName,
  valueName,
}: {
  items: InfoItem[];
  onChange: (items: InfoItem[]) => void;
  labelName: string;
  valueName: string;
}) {
  const set = (index: number, patch: Partial<InfoItem>) =>
    onChange(items.map((item, i) => (i === index ? { ...item, ...patch } : item)));
  return (
    <div className="space-y-3">
      {items.map((item, i) => (
        <div key={i} className="grid grid-cols-[minmax(0,1fr)_auto] gap-2 rounded-xl border border-border p-3">
          <div className="space-y-2">
            <Input aria-label={`${labelName} ${i + 1}`} placeholder={labelName} value={item.label} onChange={(e) => set(i, { label: e.target.value })} />
            <Input aria-label={`${valueName} ${i + 1}`} placeholder={valueName} value={item.value} onChange={(e) => set(i, { value: e.target.value })} />
          </div>
          <Button type="button" variant="ghost" size="icon" aria-label={`Remove row ${i + 1}`} onClick={() => onChange(items.filter((_, n) => n !== i))}>
            <Trash2 aria-hidden />
          </Button>
        </div>
      ))}
      <Button type="button" variant="outline" size="sm" onClick={() => onChange([...items, { label: "", value: "" }])}>
        Add a row
      </Button>
    </div>
  );
}

/** Removes every row marked as sample data, in one action. */
export function ClearSampleButton() {
  const clear = useSave(async () => must(await supabase.rpc("clear_sample_data")), "Sample data cleared.");
  return (
    <ConfirmButton
      label="Clear sample data"
      title="Clear sample data?"
      description="This removes the sample guests, events, menus, announcement, info sections, map pins and placeholder addresses. Anything you added yourself stays."
      confirmLabel="Clear sample data"
      onConfirm={() => clear.mutate(undefined)}
      trigger={
        <Button variant="outline" disabled={clear.isPending}>
          <Trash2 aria-hidden />
          Clear sample data
        </Button>
      }
    />
  );
}
