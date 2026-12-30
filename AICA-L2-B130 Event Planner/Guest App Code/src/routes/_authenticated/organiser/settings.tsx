import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";

import { ThemeSwatches } from "@/components/app/ThemePicker";
import { Field, PageTitle, SkeletonCards } from "@/components/app/ui";
import { ClearSampleButton } from "@/components/organiser/kit";
import { OrganisersCard } from "@/components/organiser/OrganisersCard";
import { PinEditor } from "@/components/organiser/PinEditor";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { supabase } from "@/integrations/supabase/client";
import { must, useSave } from "@/lib/organiser";

export const Route = createFileRoute("/_authenticated/organiser/settings")({
  component: SettingsPage,
});

function CodeForm({ initial }: { initial: string }) {
  const [code, setCode] = useState(initial);
  const save = useSave(
    async (value: string) =>
      must(await supabase.from("settings").update({ wedding_code: value.trim(), updated_at: new Date().toISOString() }).eq("id", true)),
    "Wedding code changed.",
  );
  return (
    <form
      className="panel space-y-4 p-5"
      onSubmit={(e) => {
        e.preventDefault();
        if (code.trim().length >= 4) save.mutate(code);
      }}
    >
      <h2 className="text-2xl font-semibold">Wedding code</h2>
      <Field label="Code guests type on the first screen" hint="Capital or small letters both work. Phones that already entered the old code stay signed in.">
        <Input value={code} onChange={(e) => setCode(e.target.value)} minLength={4} maxLength={60} required autoComplete="off" />
      </Field>
      <p className="text-muted-foreground">Choose a private wedding code before sharing the app.</p>
      <Button type="submit" disabled={save.isPending}>
        Save code
      </Button>
    </form>
  );
}

function GroupLinkForm({ initial }: { initial: string }) {
  const [link, setLink] = useState(initial);
  const save = useSave(
    async (value: string) => must(await supabase.from("settings").update({ whatsapp_group_link: value.trim() }).eq("id", true)),
    "WhatsApp group link saved.",
  );
  return (
    <form
      className="panel space-y-4 p-5"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(link);
      }}
    >
      <h2 className="text-2xl font-semibold">WhatsApp group link</h2>
      <Field label="Invite link" hint="Leave empty to hide the link from guests.">
        <Input type="url" value={link} onChange={(e) => setLink(e.target.value)} placeholder="https://chat.whatsapp.com/..." />
      </Field>
      <Button type="submit" disabled={save.isPending}>
        Save link
      </Button>
    </form>
  );
}

function PhotosLinkForm({ initial }: { initial: string }) {
  const [link, setLink] = useState(initial);
  const save = useSave(
    async (value: string) => must(await supabase.from("settings").update({ photos_link: value.trim() }).eq("id", true)),
    "Photos link saved.",
  );
  return (
    <form
      className="panel space-y-4 p-5"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate(link);
      }}
    >
      <h2 className="text-2xl font-semibold">Dropbox link for full-quality photos</h2>
      <Field label="File request link" hint="Guests see an Upload originals button on the Photos page. Leave empty to hide it.">
        <Input type="url" value={link} onChange={(e) => setLink(e.target.value)} placeholder="https://www.dropbox.com/request/..." />
      </Field>
      <Button type="submit" disabled={save.isPending}>
        Save link
      </Button>
    </form>
  );
}

function SettingsPage() {
  const settings = useQuery({
    queryKey: ["org", "settings"],
    queryFn: async () => must(await supabase.from("settings").select("wedding_code, whatsapp_group_link, photos_link").maybeSingle()),
  });
  return (
    <div className="space-y-6">
      <PageTitle title="Settings" />
      {settings.isPending ? (
        <SkeletonCards count={2} />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2 lg:items-start">
          <CodeForm initial={settings.data?.wedding_code ?? ""} />
          <GroupLinkForm initial={settings.data?.whatsapp_group_link ?? ""} />
          <PhotosLinkForm initial={settings.data?.photos_link ?? ""} />
        </div>
      )}
      <PinEditor />
      <OrganisersCard />
      <section className="panel p-5">
        <h2 className="text-2xl font-semibold">Appearance</h2>
        <p className="mb-4 text-muted-foreground">Saved on this device only.</p>
        <ThemeSwatches />
      </section>
      <section className="panel flex flex-wrap items-center justify-between gap-4 p-5">
        <div className="min-w-0">
          <h2 className="text-2xl font-semibold">Sample data</h2>
          <p className="text-muted-foreground">Removes everything marked as sample in one go.</p>
        </div>
        <ClearSampleButton />
      </section>
    </div>
  );
}
