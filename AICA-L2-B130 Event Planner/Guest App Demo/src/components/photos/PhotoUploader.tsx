import { useQueryClient } from "@tanstack/react-query";
import { Camera } from "lucide-react";
import { useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { supabase } from "@/integrations/supabase/client";
import { resizeImage } from "@/lib/image-resize";
import {
  PHOTO_BUCKET,
  PHOTO_FULL_EDGE,
  PHOTO_FULL_QUALITY,
  PHOTO_THUMB_EDGE,
  PHOTO_THUMB_QUALITY,
  PHOTOS_PER_PHONE,
  PHOTOS_PER_PICK,
} from "@/lib/photos";
import { finishPhotoUpload, startPhotoUpload } from "@/lib/photos.functions";

type Outcome = "done" | "too-many" | "limit" | "failed";

async function uploadOne(token: string, file: File): Promise<Outcome> {
  const started = await startPhotoUpload({ data: { token } });
  if (!started.ok) return started.reason === "too-many" || started.reason === "limit" ? started.reason : "failed";
  const { target } = started;
  const [full, small] = await Promise.all([
    resizeImage(file, PHOTO_FULL_EDGE, PHOTO_FULL_QUALITY),
    resizeImage(file, PHOTO_THUMB_EDGE, PHOTO_THUMB_QUALITY),
  ]);
  const store = supabase.storage.from(PHOTO_BUCKET);
  const [a, b] = await Promise.all([
    store.uploadToSignedUrl(target.path, target.token, full.blob, { contentType: "image/jpeg" }),
    store.uploadToSignedUrl(target.thumb, target.thumbToken, small.blob, { contentType: "image/jpeg" }),
  ]);
  if (a.error || b.error) return "failed";
  const saved = await finishPhotoUpload({ data: { token, id: target.id, width: full.width, height: full.height } });
  return saved.ok ? "done" : "failed";
}

/** Picks photos from the phone, shrinks them, and adds them to the gallery one at a time. */
export function PhotoUploader({ token }: { token: string }) {
  const input = useRef<HTMLInputElement>(null);
  const client = useQueryClient();
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  const onPick = async (files: File[]) => {
    const picked = files.slice(0, PHOTOS_PER_PICK);
    if (picked.length === 0) return;
    setBusy(true);
    let done = 0;
    let failed = 0;
    let limited = false;
    let capped = false;
    for (const [i, file] of picked.entries()) {
      setStatus(`Adding photo ${i + 1} of ${picked.length}...`);
      const outcome = await uploadOne(token, file).catch((): Outcome => "failed");
      if (outcome === "done") done += 1;
      else if (outcome === "too-many" || outcome === "limit") {
        limited = outcome === "too-many";
        capped = outcome === "limit";
        break;
      } else failed += 1;
    }
    setBusy(false);
    if (input.current) input.current.value = "";
    const parts = [`${done} added.`];
    if (failed > 0) parts.push(`${failed} could not be added. Check your signal and try those again.`);
    if (limited) parts.push("You have added a lot of photos this hour. Please try again a little later.");
    if (capped) parts.push(`You have reached the limit of ${PHOTOS_PER_PHONE} photos from this phone. You can delete some of yours to add more.`);
    if (files.length > PHOTOS_PER_PICK) parts.push(`Up to ${PHOTOS_PER_PICK} photos at a time.`);
    setStatus(parts.join(" "));
    await client.invalidateQueries({ queryKey: ["photos"] });
  };

  return (
    <div className="space-y-2">
      <input
        ref={input}
        type="file"
        accept="image/*"
        multiple
        className="sr-only"
        onChange={(e) => void onPick(Array.from(e.target.files ?? []))}
        aria-label="Choose photos to add"
      />
      <Button size="lg" onClick={() => input.current?.click()} disabled={busy} className="w-full sm:w-auto">
        <Camera aria-hidden />
        {busy ? "Adding..." : "Add photos"}
      </Button>
      {status ? (
        <p role="status" className="text-muted-foreground">
          {status}
        </p>
      ) : null}
    </div>
  );
}