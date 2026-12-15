import { PhotoFileError } from "./api/errors";

/** The same limits the API applies (backend/app/domain/images.py). */
export const ACCEPTED_IMAGE_TYPES = "image/jpeg,image/png,image/webp";
const MAX_BYTES = 10 * 1024 * 1024;

// Larger files are shrunk in the browser first: a phone photo of several MB becomes a
// few hundred KB, which uploads quickly on mobile data. The server resizes again anyway.
const SHRINK_ABOVE_BYTES = 1.5 * 1024 * 1024;
const SHRINK_TO_PX = 2048;

/** Check the file and make it smaller when that helps. Returns what to upload. */
export async function prepareImage(file: File): Promise<{ blob: Blob; name: string }> {
  if (!ACCEPTED_IMAGE_TYPES.split(",").includes(file.type)) {
    throw new PhotoFileError("JPEG・PNG・WebPの画像を選んでください。");
  }
  if (file.size > SHRINK_ABOVE_BYTES) {
    const smaller = await shrink(file).catch(() => null);
    if (smaller) return { blob: smaller, name: "photo.jpg" };
  }
  if (file.size > MAX_BYTES) throw new PhotoFileError("10MB以下の画像を選んでください。");
  return { blob: file, name: file.name };
}

async function shrink(file: File): Promise<Blob | null> {
  // from-image: phones store the rotation in EXIF; draw the picture upright.
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  const scale = Math.min(1, SHRINK_TO_PX / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d")?.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.9));
  return blob && blob.size < file.size ? blob : null;
}
