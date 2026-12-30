import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { Download, ImageOff } from "lucide-react";
import { useState } from "react";

import { EmptyState, PageTitle, SkeletonCards } from "@/components/app/ui";
import { ConfirmButton } from "@/components/organiser/kit";
import { Button } from "@/components/ui/button";
import { supabase } from "@/integrations/supabase/client";
import { must, useSave } from "@/lib/organiser";
import { PHOTO_BUCKET, PHOTOS_PER_PAGE } from "@/lib/photos";
import { formatWhen } from "@/lib/wedding";
import { makeZip } from "@/lib/zip";

export const Route = createFileRoute("/_authenticated/organiser/photos")({
  component: PhotosAdmin,
});

const COLUMNS = "id, guest_name, path, thumb_path, created_at";

async function loadPage(cursor: string | null) {
  let query = supabase.from("guest_photos").select(COLUMNS).order("created_at", { ascending: false }).limit(PHOTOS_PER_PAGE + 1);
  if (cursor) query = query.lt("created_at", cursor);
  const rows = must(await query) ?? [];
  const shown = rows.slice(0, PHOTOS_PER_PAGE);
  const signed = shown.length
    ? (must(await supabase.storage.from(PHOTO_BUCKET).createSignedUrls(shown.map((p) => p.thumb_path), 3600)) ?? [])
    : [];
  const thumbs = new Map(signed.flatMap((s) => (s.path && s.signedUrl ? [[s.path, s.signedUrl] as const] : [])));
  const last = shown.at(-1);
  return { rows: shown.map((p) => ({ ...p, thumb: thumbs.get(p.thumb_path) ?? "" })), next: rows.length > PHOTOS_PER_PAGE && last ? last.created_at : null };
}

type Shown = Awaited<ReturnType<typeof loadPage>>["rows"][number];

function PhotosAdmin() {
  const client = useQueryClient();
  const [zipping, setZipping] = useState(false);
  const [problem, setProblem] = useState("");
  const gallery = useInfiniteQuery({
    queryKey: ["org", "photos"],
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => loadPage(pageParam),
    getNextPageParam: (last) => last.next,
  });
  const photos = gallery.data?.pages.flatMap((p) => p.rows) ?? [];

  const remove = useSave(async (photo: Shown) => {
    await supabase.storage.from(PHOTO_BUCKET).remove([photo.path, photo.thumb_path]);
    must(await supabase.from("guest_photos").delete().eq("id", photo.id));
    await client.invalidateQueries({ queryKey: ["org", "photos"] });
  }, "Photo removed.");

  const download = async (list: Shown[]) => {
    setZipping(true);
    setProblem("");
    try {
      const signed = must(await supabase.storage.from(PHOTO_BUCKET).createSignedUrls(list.map((p) => p.path), 3600)) ?? [];
      const urls = new Map(signed.flatMap((s) => (s.path && s.signedUrl ? [[s.path, s.signedUrl] as const] : [])));
      const entries = [];
      for (const [i, p] of list.entries()) {
        const url = urls.get(p.path);
        if (!url) continue;
        const res = await fetch(url);
        if (!res.ok) throw new Error("A photo could not be downloaded.");
        const who = p.guest_name.replace(/[^\p{L}\p{N} ]/gu, "").trim() || "guest";
        entries.push({ name: `${String(i + 1).padStart(3, "0")} ${who} ${p.id.slice(0, 6)}.jpg`, data: new Uint8Array(await res.arrayBuffer()) });
      }
      const link = document.createElement("a");
      link.href = URL.createObjectURL(makeZip(entries));
      link.download = `guest-photos-${new Date().toISOString().slice(0, 10)}.zip`;
      link.click();
      URL.revokeObjectURL(link.href);
    } catch {
      setProblem("The download did not finish. Check your signal and try again.");
    } finally {
      setZipping(false);
    }
  };

  return (
    <div>
      <PageTitle
        title="Guest photos"
        lead="Photos guests have added. Remove any that should not be there. Download saves the photos shown below as one zip file."
        action={
          photos.length > 0 ? (
            <Button variant="outline" onClick={() => void download(photos)} disabled={zipping}>
              <Download aria-hidden />
              {zipping ? "Preparing..." : `Download ${photos.length} shown`}
            </Button>
          ) : null
        }
      />
      {problem ? (
        <p role="alert" className="mb-3 font-semibold text-destructive">
          {problem}
        </p>
      ) : null}
      {gallery.isPending ? (
        <SkeletonCards />
      ) : photos.length === 0 ? (
        <EmptyState icon={ImageOff} text="No guest photos yet." />
      ) : (
        <>
          <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            {photos.map((p) => (
              <li key={p.id} className="panel overflow-hidden">
                <img src={p.thumb} alt="" loading="lazy" className="aspect-square w-full object-cover" />
                <div className="flex items-center justify-between gap-1 p-2">
                  <span className="min-w-0 text-sm">
                    <span className="block truncate font-semibold">{p.guest_name || "Guest"}</span>
                    <span className="block truncate text-muted-foreground">{formatWhen(p.created_at)}</span>
                  </span>
                  <ConfirmButton
                    label={`Remove photo from ${p.guest_name || "guest"}`}
                    title="Remove this photo?"
                    description="It disappears from the gallery for everyone. This cannot be undone."
                    confirmLabel="Remove"
                    onConfirm={() => remove.mutate(p)}
                  />
                </div>
              </li>
            ))}
          </ul>
          {gallery.hasNextPage ? (
            <Button className="mt-4" variant="outline" onClick={() => void gallery.fetchNextPage()} disabled={gallery.isFetchingNextPage}>
              Show more
            </Button>
          ) : null}
        </>
      )}
    </div>
  );
}