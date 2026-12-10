/** Phone photos are 4-12 MB. Shrinking them in the browser makes the upload several times faster on mobile data, and
 *  the server downsizes again for the model anyway, so nothing useful is lost at 2400 px. */

export const MAX_SIDE = 2400;
export const KEEP_AS_IS_BYTES = 1_500_000;

export class ImageError extends Error {}

/** Scale (width, height) down so the longer side is at most `maxSide`; never scale up. */
export function targetSize(width: number, height: number, maxSide: number): { width: number; height: number } {
  const scale = Math.min(1, maxSide / Math.max(width, height));
  return { width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale)) };
}

/** A small JPEG of the photo, upright. `imageOrientation: "from-image"` applies the camera's rotation flag while
 *  decoding, and drawing onto a canvas bakes the result into the pixels, so nothing downstream has to know about EXIF. */
export async function shrinkImage(file: File, maxSide = MAX_SIDE, quality = 0.85): Promise<Blob> {
  if (file.type === "image/jpeg" && file.size <= KEEP_AS_IS_BYTES) return file; // already small: do not re-compress
  let bitmap: ImageBitmap;
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    throw new ImageError(`Could not read "${file.name}". Try taking the photo again, or choose a JPEG or PNG.`);
  }
  const { width, height } = targetSize(bitmap.width, bitmap.height, maxSide);
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d");
  if (!context) throw new ImageError("This browser cannot prepare photos for upload.");
  context.drawImage(bitmap, 0, 0, width, height);
  bitmap.close();
  return new Promise((resolve, reject) =>
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new ImageError("Could not prepare the photo for upload."))),
      "image/jpeg",
      quality,
    ),
  );
}
