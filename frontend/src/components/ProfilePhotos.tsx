import { useState } from "react";
import type { ProfilePhoto } from "../types/api";
import { Sheet } from "./ui/Sheet";

/** The photos with a self-introduction, as a grid; a tap shows one large. */
export function ProfilePhotos({ photos, nickname }: { photos: ProfilePhoto[]; nickname: string }) {
  const [open, setOpen] = useState<ProfilePhoto | null>(null);
  if (photos.length === 0) return null;

  return (
    <>
      <ul className="photo-grid" aria-label={`${nickname}さんの写真`}>
        {photos.map((p, i) => (
          <li key={p.id}>
            <button type="button" onClick={() => setOpen(p)} aria-label={`写真${i + 1}を拡大`}>
              <img src={p.url} alt="" loading="lazy" decoding="async" />
            </button>
          </li>
        ))}
      </ul>
      {open && (
        <Sheet title={`${nickname}さんの写真`} onClose={() => setOpen(null)}>
          <img className="photo-large" src={open.url} alt="" />
        </Sheet>
      )}
    </>
  );
}
