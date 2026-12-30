import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useServerFn } from "@tanstack/react-start";
import { BookOpenText, KeyRound, Lock, Pencil, PlusCircle } from "lucide-react";
import { useState, type FormEvent } from "react";
import { toast } from "sonner";

import { EmptyState, Field, PageTitle, SkeletonCards } from "@/components/app/ui";
import { ConfirmButton } from "@/components/organiser/kit";
import { ResourceDialog, type ResourceSubmit } from "@/components/songbook/ResourceDialog";
import { ResourceList } from "@/components/songbook/ResourceList";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { supabase } from "@/integrations/supabase/client";
import {
  contributorDelete,
  contributorSave,
  contributorUploadUrl,
  getContributorStatus,
  lockContributorAccess,
  unlockContributorAccess,
} from "@/lib/contributor.functions";
import { useGuest } from "@/lib/guest-store";
import { pageHead } from "@/lib/route-utils";
import type { Resource } from "@/lib/songbook";

export const Route = createFileRoute("/songbook")({
  head: () => pageHead("Programme & Songbook", "Programmes, songs and readings."),
  component: SongbookPage,
});

function CodeBox({ onDone }: { onDone: () => void }) {
  const { token } = useGuest();
  const unlock = useServerFn(unlockContributorAccess);
  const [code, setCode] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!token || !code.trim()) return;
    setBusy(true);
    setMessage("");
    try {
      const res = await unlock({ data: { token, code } });
      if (res.signedOut) setMessage("This phone needs the wedding code again. Go back to the start.");
      else if (res.result.ok) {
        setCode("");
        onDone();
      } else if (res.result.reason === "wrong") {
        setMessage(`That code is not right. ${res.result.triesLeft} ${res.result.triesLeft === 1 ? "try" : "tries"} left.`);
      } else if (res.result.reason === "paused") {
        setMessage(`Too many wrong tries. Please try again in ${res.result.minutes} minutes.`);
      } else {
        setMessage("This code is already open on two phones. Ask the organiser for help.");
      }
    } catch {
      setMessage("We could not check the code. Check your signal and try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <details className="panel p-4">
      <summary className="min-h-11 cursor-pointer py-2 text-lg font-semibold">Songbook helper? Type your code</summary>
      <form onSubmit={submit} className="mt-3 max-w-md space-y-3">
        <Field label="Your personal code" hint="The organiser gave you this to add and edit songs and readings.">
          <Input
            value={code}
            onChange={(e) => setCode(e.target.value)}
            autoCapitalize="characters"
            autoComplete="off"
            autoCorrect="off"
            spellCheck={false}
            className="h-12 text-center text-xl tracking-widest"
          />
        </Field>
        {message ? (
          <p role="alert" className="font-semibold text-destructive">
            {message}
          </p>
        ) : null}
        <Button type="submit" disabled={busy || !code.trim()}>
          <KeyRound aria-hidden /> {busy ? "Checking" : "Open editing"}
        </Button>
      </form>
    </details>
  );
}

function SongbookPage() {
  const { data, token, refresh } = useGuest();
  const queryClient = useQueryClient();
  const status = useServerFn(getContributorStatus);
  const upload = useServerFn(contributorUploadUrl);
  const save = useServerFn(contributorSave);
  const remove = useServerFn(contributorDelete);
  const lock = useServerFn(lockContributorAccess);
  const [editing, setEditing] = useState<Resource | "new" | null>(null);
  const [saving, setSaving] = useState(false);

  const who = useQuery({
    queryKey: ["contributor", token],
    enabled: Boolean(token),
    queryFn: () => status({ data: { token: token ?? "" } }),
    gcTime: 0,
    staleTime: 0,
  });
  const name = who.data?.name ?? null;
  const reload = () => {
    void queryClient.invalidateQueries({ queryKey: ["contributor"] });
    refresh();
  };

  const submit = async (value: ResourceSubmit) => {
    if (!token) return;
    setSaving(true);
    try {
      let uploaded: { path: string; name: string } | null = null;
      if (value.file) {
        const target = await upload({
          data: {
            token,
            fileName: value.file.name,
            type: value.file.type === "application/pdf" || value.file.type === "image/png" ? value.file.type : "image/jpeg",
            size: value.file.size,
          },
        });
        const sent = await supabase.storage.from("wedding-files").uploadToSignedUrl(target.path, target.token, value.file, {
          contentType: value.file.type,
        });
        if (sent.error) throw new Error(sent.error.message);
        uploaded = { path: target.path, name: value.file.name };
      }
      await save({
        data: {
          token,
          id: editing && editing !== "new" ? editing.id : null,
          input: value.input,
          upload: uploaded,
          removeFile: value.removeFile,
        },
      });
      toast.success("Saved.");
      setEditing(null);
      reload();
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "That did not save. Please try again.");
    } finally {
      setSaving(false);
    }
  };

  if (!data) return <SkeletonCards />;

  return (
    <div className="space-y-6">
      <PageTitle title="Programme & Songbook" />
      {name ? (
        <section className="panel flex flex-wrap items-center justify-between gap-3 p-4">
          <p>
            Editing as <strong>{name}</strong>.
          </p>
          <div className="flex flex-wrap gap-2">
            <Button onClick={() => setEditing("new")}>
              <PlusCircle aria-hidden /> Add an item
            </Button>
            <Button
              variant="ghost"
              onClick={() => void lock({ data: { token: token ?? "" } }).then(reload, () => toast.error("Could not lock this phone."))}
            >
              <Lock aria-hidden /> Lock this phone
            </Button>
          </div>
        </section>
      ) : who.data ? (
        <CodeBox onDone={reload} />
      ) : null}

      {data.resources.length === 0 ? (
        <EmptyState icon={BookOpenText} text="Programmes, songs and readings will appear here soon." />
      ) : (
        <ResourceList
          items={data.resources}
          events={data.events}
          actions={
            name
              ? (item) => (
                  <>
                    <Button size="sm" variant="outline" onClick={() => setEditing(item)}>
                      <Pencil aria-hidden /> Edit
                    </Button>
                    <ConfirmButton
                      label={`Delete ${item.title}`}
                      title="Delete this item?"
                      description="Everyone will stop seeing it. This cannot be undone."
                      confirmLabel="Delete"
                      onConfirm={() =>
                        void remove({ data: { token: token ?? "", id: item.id } }).then(
                          () => {
                            toast.success("Deleted.");
                            reload();
                          },
                          () => toast.error("That did not delete. Please try again."),
                        )
                      }
                    />
                  </>
                )
              : undefined
          }
        />
      )}

      {editing ? (
        <ResourceDialog item={editing === "new" ? null : editing} events={data.events} saving={saving} onSubmit={(v) => void submit(v)} onClose={() => setEditing(null)} />
      ) : null}
    </div>
  );
}