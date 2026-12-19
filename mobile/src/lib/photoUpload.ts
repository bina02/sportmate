import * as ImagePicker from "expo-image-picker";
import { PhotoFileError } from "../api/errors";
import type { UploadFile } from "../api/client";

/** The same limit the API applies (backend/app/domain/images.py). */
const MAX_BYTES = 10 * 1024 * 1024;
const ACCEPTED = ["image/jpeg", "image/png", "image/webp"];

/**
 * Let the user pick a photo from their library. Resolves to the file to upload, or
 * null when they cancel. The picker re-encodes to JPEG at 0.85, which keeps a phone
 * photo to a few hundred KB; the server resizes again anyway.
 */
export async function pickImage({ square = false }: { square?: boolean } = {}): Promise<UploadFile | null> {
  const result = await ImagePicker.launchImageLibraryAsync({
    mediaTypes: ["images"],
    allowsEditing: true,
    aspect: square ? [1, 1] : [16, 10],
    quality: 0.85,
  });
  if (result.canceled || !result.assets[0]) return null;
  const asset = result.assets[0];
  const type = asset.mimeType ?? "image/jpeg";
  if (!ACCEPTED.includes(type)) throw new PhotoFileError("JPEG・PNG・WebPの画像を選んでください。");
  if (asset.fileSize && asset.fileSize > MAX_BYTES) throw new PhotoFileError("10MB以下の画像を選んでください。");
  const ext = type === "image/png" ? "png" : type === "image/webp" ? "webp" : "jpg";
  return { uri: asset.uri, name: asset.fileName ?? `photo.${ext}`, type };
}
