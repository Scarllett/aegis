/**
 * KURGUSAL "Örnek Liman" varlık envanteri — tek kaynak: shared/port_assets.json
 * (backend/aegis_api/assets.py de aynı dosyayı okur).
 * Backend her alarma 'asset' alanını ekler; eski kayıtlar için servis eşlemesi yedektir.
 */

import portAssets from "../../../shared/port_assets.json";

export const PORT_NAME = portAssets.port_name;
export const ASSETS = portAssets.assets;

export const ASSET_BY_ID = Object.fromEntries(ASSETS.map((a) => [a.id, a]));

/** Edge-IIoTset test ortamı adres kuralları (backend: aegis_api/assets.py) */
export const EDGE_ENDPOINTS = portAssets.edge_endpoints ?? [];
export const endpointsForAsset = (id) => EDGE_ENDPOINTS.filter((r) => r.asset === id);

const SERVICE_TO_ASSET = Object.fromEntries(
  ASSETS.flatMap((asset) => asset.services.map((service) => [service, asset.id])),
);

export const assetForService = (service) => SERVICE_TO_ASSET[service] ?? null;

/**
 * Olayın varlık kimliği. Backend v3 olay kaydında 'asset' bir nesnedir ({id, name, ...});
 * eşleşmeyen olaylarda null'dır. (Eski NSL-KDD kayıtlarında metin ya da servis eşlemesiydi.)
 */
export function resolveAssetId(incident) {
  const asset = incident?.asset;
  const id = typeof asset === "string" ? asset : asset?.id;
  if (id && ASSET_BY_ID[id]) return id;
  return assetForService(incident?.traffic?.service);
}
