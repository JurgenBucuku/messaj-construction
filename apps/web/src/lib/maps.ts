// Google Maps URLs built from a project's latitude/longitude. No API key: the embed uses the
// public `output=embed` view (satellite, pin with the project name as its label) and the link
// opens maps.google.com. If Google ever restricts the keyless embed, switch mapEmbedUrl to the
// Maps Embed API (https://www.google.com/maps/embed/v1/view).
export function mapEmbedUrl(
  lat: number | string,
  lng: number | string,
  opts: { label?: string; locale?: string; zoom?: number } = {},
): string {
  const { label, locale = "sq", zoom = 17 } = opts;
  const q = label ? `${lat},${lng}(${label.replace(/[()]/g, "")})` : `${lat},${lng}`;
  const params = new URLSearchParams({ q, t: "k", z: String(zoom), hl: locale, output: "embed" });
  return `https://maps.google.com/maps?${params}`;
}

export function mapLinkUrl(lat: number | string, lng: number | string): string {
  return `https://www.google.com/maps?q=${lat},${lng}`;
}
