import { fetchFileAccessUrl } from "@/api/storage";
import type { FileAsset } from "@/types/material";

/** Resolve a stored file asset into a display URL when needed. */
export async function resolveFileAssetUrl(asset?: FileAsset | null) {
  if (!asset) return "";
  if (asset.url) return asset.url;
  if (!asset.key) return "";
  const result = await fetchFileAccessUrl({ key: asset.key, expiresSeconds: 600 });
  return result.url;
}
