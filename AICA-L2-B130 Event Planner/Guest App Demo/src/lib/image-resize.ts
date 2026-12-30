export type ResizedImage = { blob: Blob; width: number; height: number };

function toBlob(canvas: HTMLCanvasElement, quality: number): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("Could not prepare the photo."))), "image/jpeg", quality);
  });
}

/** Shrinks a photo so its longest side is at most `maxEdge` pixels, saved as a JPEG. Never enlarges. */
export async function resizeImage(file: Blob, maxEdge: number, quality: number): Promise<ResizedImage> {
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  try {
    const scale = Math.min(1, maxEdge / Math.max(bitmap.width, bitmap.height));
    const width = Math.max(1, Math.round(bitmap.width * scale));
    const height = Math.max(1, Math.round(bitmap.height * scale));
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("This phone cannot prepare photos.");
    ctx.drawImage(bitmap, 0, 0, width, height);
    return { blob: await toBlob(canvas, quality), width, height };
  } finally {
    bitmap.close();
  }
}