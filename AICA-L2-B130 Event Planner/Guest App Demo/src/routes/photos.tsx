import { useInfiniteQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { ExternalLink, ImageOff, Trash2 } from "lucide-react";
import { useState } from "react";

import { EmptyState, PageTitle, SkeletonCards } from "@/components/app/ui";
import { PhotoUploader } from "@/components/photos/PhotoUploader";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { useGuest } from "@/lib/guest-store";
import type { GalleryPhoto } from "@/lib/photos";
import { deleteMyPhoto, getPhotos } from "@/lib/photos.functions";
import { pageHead } from "@/lib/route-utils";

export const Route = createFileRoute("/photos")({
  head: () => pageHead("Photos", "Share your photos from the celebration and see everyone else's."),
  component: Photos,
});

function Photos() {
  const { token } = useGuest();
  const client = useQueryClient();
  const [open, setOpen] = useState<GalleryPhoto | null>(null);
  const [mine, setMine] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [problem, setProblem] = useState("");
  const gallery = useInfiniteQuery({
    queryKey: ["photos", token, mine],
    enabled: Boolean(token),
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) => getPhotos({ data: { token: token ?? "", cursor: pageParam, mine } }),
    getNextPageParam: (last) => (last.signedOut ? null : last.next),
    refetchInterval: 60_000,
  });

  const close = () => {
    setOpen(null);
    setConfirming(false);
    setProblem("");
  };
  const removeMine = async (photo: GalleryPhoto) => {
    setProblem("");
    try {
      const res = await deleteMyPhoto({ data: { token: token ?? "", id: photo.id } });
      if (!res.ok) throw new Error("not deleted");
      close();
      await client.invalidateQueries({ queryKey: ["photos"] });
    } catch {
      setProblem("The photo could not be deleted. Check your signal and try again.");
    }
  };

  if (!token) return <SkeletonCards count={3} />;
  const pages = gallery.data?.pages ?? [];
  const photos = pages.flatMap((p) => (p.signedOut ? [] : p.photos));
  const link = pages.flatMap((p) => (p.signedOut ? [] : [p.link])).find(Boolean) ?? "";

  return (
    <div className="space-y-5">
      <PageTitle title="Photos" lead="Add your photos so everyone can see them. Photos are shrunk a little so they load quickly on phones." />
      <PhotoUploader token={token} />
      {link ? (
        <div className="panel space-y-2 p-4">
          <p className="font-semibold">Want to share the full-quality originals?</p>
          <p className="text-muted-foreground">
            These go to the family&apos;s Dropbox and do not show in this gallery.
          </p>
          <Button asChild variant="outline">
            <a href={link} target="_blank" rel="noreferrer">
              <ExternalLink aria-hidden />
              Upload originals to Dropbox
            </a>
          </Button>
        </div>
      ) : null}

      <div className="flex gap-2">
        <Button variant={mine ? "outline" : "default"} size="sm" onClick={() => setMine(false)}>
          Everyone&apos;s photos
        </Button>
        <Button variant={mine ? "default" : "outline"} size="sm" onClick={() => setMine(true)}>
          My photos
        </Button>
      </div>

      {gallery.isPending ? (
        <SkeletonCards count={3} />
      ) : photos.length === 0 ? (
        <EmptyState icon={ImageOff} text={mine ? "You have not added any photos from this phone yet." : "No photos yet. Be the first to add one."} />
      ) : (
        <>
          <ul className="grid grid-cols-3 gap-1.5 sm:grid-cols-4 lg:grid-cols-6">
            {photos.map((p) => (
              <li key={p.id}>
                <button type="button" onClick={() => setOpen(p)} className="block aspect-square w-full overflow-hidden rounded-lg bg-soft">
                  <img src={p.thumb_url} alt={p.guest_name ? `Photo from ${p.guest_name}` : "Guest photo"} loading="lazy" className="h-full w-full object-cover" />
                </button>
              </li>
            ))}
          </ul>
          {gallery.hasNextPage ? (
            <Button variant="outline" onClick={() => void gallery.fetchNextPage()} disabled={gallery.isFetchingNextPage}>
              {gallery.isFetchingNextPage ? "Loading..." : "Show more"}
            </Button>
          ) : null}
        </>
      )}

      <Dialog open={open !== null} onOpenChange={(o) => !o && close()}>
        <DialogContent className="max-w-3xl">
          <DialogTitle>{open?.guest_name ? `Photo from ${open.guest_name}` : "Guest photo"}</DialogTitle>
          <DialogDescription className="sr-only">A larger view of the photo.</DialogDescription>
          {open ? (
            <div className="space-y-3">
              <img src={open.full_url} alt={open.guest_name ? `Photo from ${open.guest_name}` : "Guest photo"} className="max-h-[70vh] w-full rounded-lg object-contain" />
              <Button asChild variant="outline">
                <a href={open.full_url} target="_blank" rel="noreferrer">
                  <ExternalLink aria-hidden />
                  Open full size
                </a>
              </Button>
              {open.mine ? (
                confirming ? (
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold">Delete this photo for everyone?</span>
                    <Button variant="destructive" size="sm" onClick={() => void removeMine(open)}>
                      Yes, delete
                    </Button>
                    <Button variant="outline" size="sm" onClick={() => setConfirming(false)}>
                      Keep it
                    </Button>
                  </div>
                ) : (
                  <Button variant="ghost" className="text-destructive" onClick={() => setConfirming(true)}>
                    <Trash2 aria-hidden />
                    Delete my photo
                  </Button>
                )
              ) : null}
              {problem ? (
                <p role="alert" className="font-semibold text-destructive">
                  {problem}
                </p>
              ) : null}
            </div>
          ) : null}
        </DialogContent>
      </Dialog>
    </div>
  );
}