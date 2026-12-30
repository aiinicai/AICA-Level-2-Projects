import { useEffect, useState } from "react";

import { cn } from "@/lib/utils";

/** The couple's photos, in the order they fade through. `position` keeps their faces in frame when the photo is cropped. */
const PHOTOS = [
  { file: "couple-1", position: "50% 28%", alt: "Sean and Karen sitting together in front of their S and K monogram" },
  { file: "couple-2", position: "50% 22%", alt: "Sean and Karen standing together, smiling" },
  { file: "couple-3", position: "50% 20%", alt: "Sean and Karen smiling at each other" },
];

const CHANGE_EVERY_MS = 5500;

/**
 * The couple's photos filling whatever frame they are placed in, fading slowly from one to the next.
 * Tapping a dot picks a photo and stops the changing. Guests who prefer less motion see a still photo.
 * The parent sets the size and shape; this fills it.
 */
export function CouplePhotos({ className, dots = true }: { className?: string; dots?: boolean }) {
  const [index, setIndex] = useState(0);
  const [moving, setMoving] = useState(true);

  useEffect(() => {
    if (!moving || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const id = window.setInterval(() => setIndex((i) => (i + 1) % PHOTOS.length), CHANGE_EVERY_MS);
    return () => window.clearInterval(id);
  }, [moving]);

  return (
    <div className={cn("absolute inset-0", className)}>
      {PHOTOS.map((photo, i) => (
        <img
          key={photo.file}
          src={`/couple/${photo.file}-600.jpg`}
          srcSet={`/couple/${photo.file}-600.jpg 600w, /couple/${photo.file}-960.jpg 960w`}
          sizes="(min-width: 1024px) 40rem, (min-width: 768px) 36rem, 100vw"
          alt={photo.alt}
          width={600}
          height={900}
          decoding="async"
          aria-hidden={i !== index}
          {...(i === 0 ? { fetchPriority: "high" as const } : {})}
          style={{ objectPosition: photo.position }}
          className={cn(
            "absolute inset-0 h-full w-full object-cover transition-opacity duration-1000 motion-reduce:transition-none",
            i === index ? "opacity-100" : "opacity-0",
          )}
        />
      ))}
      {dots ? (
        <div
          className="absolute right-3 top-3 flex rounded-full bg-black/30 px-1 backdrop-blur-md"
          role="group"
          aria-label="Choose a photo"
        >
          {PHOTOS.map((photo, i) => (
            <button
              key={photo.file}
              type="button"
              aria-label={`Show photo ${i + 1} of ${PHOTOS.length}`}
              aria-pressed={i === index}
              className="grid h-11 w-8 place-items-center"
              onClick={() => {
                setIndex(i);
                setMoving(false);
              }}
            >
              <span className={cn("h-2 rounded-full bg-white transition-all", i === index ? "w-5" : "w-2 opacity-60")} />
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}