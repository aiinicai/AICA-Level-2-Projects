import { z } from "zod";

export const PHOTO_BUCKET = "guest-photos";
export const PHOTO_FULL_EDGE = 2400;
export const PHOTO_FULL_QUALITY = 0.85;
export const PHOTO_THUMB_EDGE = 480;
export const PHOTO_THUMB_QUALITY = 0.7;
export const PHOTOS_PER_HOUR = 80;
export const PHOTOS_PER_PHONE = 300;
export const PHOTOS_PER_PAGE = 48;
export const PHOTOS_PER_PICK = 12;

export function photoPaths(id: string): { path: string; thumb: string } {
  return { path: `photos/${id}.jpg`, thumb: `photos/${id}-t.jpg` };
}

export const photoDoneSchema = z.object({
  id: z.string().uuid(),
  width: z.number().int().min(1).max(12000),
  height: z.number().int().min(1).max(12000),
});

export type GalleryPhoto = {
  id: string;
  guest_name: string;
  thumb_url: string;
  full_url: string;
  width: number | null;
  height: number | null;
  created_at: string;
  /** True when this phone added the photo, so it may delete it. */
  mine: boolean;
};