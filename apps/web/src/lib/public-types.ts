/** Shapes of the public website API (safe for client components: no server-only code). */
export type PublicStatus = "INQUIRY";
export type Point = [number, number];
export type TooltipMode = "STANDARD" | "CODE_ONLY";
export type Region = { target_id: string | null; points: Point[]; tooltip_mode?: TooltipMode | null };
export type Regions = Record<string, Region>;
export type PublishedAsset = {
  id: string;
  kind: string;
  building: string;
  entrance: string | null;
  common_entrances?: boolean;
  view_key?: string;
  /** Facade renders: DAY, or the same camera at DUSK/NIGHT (uses the DAY render's zones). */
  lighting?: "DAY" | "DUSK" | "NIGHT";
  floor: number | null;
  unit_id: string | null;
  width: number;
  height: number;
  polygons: Record<string, [number, number][]>;
  regions?: Regions | null;
  /** Facade hover look (colour + effect); null/absent = default. */
  style?: import("./facade-style").FacadeStyle | null;
  /** Gallery pictures: name and the line under it, per language (street view). */
  title?: Record<string, string> | null;
  caption?: Record<string, string> | null;
  /** Fictional staging drawing: always labelled as such on the public site. */
  illustrative?: boolean;
  /** ERP explorer only (internal ids, draft state, version). */
  building_id?: string;
  entrance_id?: string | null;
  floor_id?: string | null;
  published?: boolean;
  version?: number;
  content_type?: string;
};
/** Homepage CMS content per language (texts) plus shared contact/social/stats fields. */
export type LandingCopy = {
  title?: string;
  introduction?: string;
  about?: string;
  contact?: string;
  explore_label?: string;
  find_label?: string;
  social_url?: string;
  experience?: string;
  phone?: string;
  email?: string;
  office_address?: string;
  facebook_url?: string;
  instagram_url?: string;
  linkedin_url?: string;
  youtube_url?: string;
  show_stats?: boolean;
  years_experience?: number | null;
  hero_image_url?: string;
  hero_video_url?: string;
};
export type SiteCopy = { sq: LandingCopy; en: LandingCopy };
export type PublicStats = {
  active_projects: number;
  completed_projects: number;
  units: number | null;
  available: number | null;
  residential_units: number | null;
  development_area: string | null;
};
export type PublicCounts = {
  units: number;
  available: number;
  reserved: number;
  sold: number;
  unsold_area: string;
};
export type PublicProject = {
  cover_id?: string | null;
  cover_illustrative?: boolean;
  public_meta?: Record<string, string> | null;
  code: string;
  slug: string;
  name: Record<string, string>;
  description: Record<string, string> | null;
  status: "PLANNING" | "IN_SALES" | "COMPLETED";
  city: string | null;
  address: string | null;
  latitude: string | null;
  longitude: string | null;
  completion_label: string | null;
  video_url: string | null;
  amenities: Record<string, unknown> | null;
  is_featured: boolean;
  floors: number[];
  unit_types: string[];
  counts: PublicCounts | null;
};
export type PublicBuilding = {
  code: string;
  name: Record<string, string>;
  entrances: string[];
  floors: number[];
  floor_counts?: { level: number; counts: PublicCounts | null }[];
  /** {level: {"sq", "en"}} of the floors that have their own name (JSON keys are strings). */
  floor_labels?: Record<string, Record<string, string>>;
};
export type PublicProjectDetail = PublicProject & {
  floor_counts: { level: number; counts: PublicCounts | null }[];
  buildings: PublicBuilding[];
  show_prices: boolean;
};
export type PublicUnit = {
  id: string;
  code: string;
  project_code: string;
  project_slug: string;
  project_name: Record<string, string>;
  building: string;
  entrance: string | null;
  floor: number;
  /** The floor's own name, e.g. {"sq": "Kati 6''"}. */
  floor_label?: Record<string, string> | null;
  unit_type: string;
  typology: string | null;
  net_area: string;
  gross_area: string;
  orientation: string | null;
  status: PublicStatus;
  price: string | null;
  price_per_m2: string | null;
};
export type PublicUnitSearch = { total: number; items: PublicUnit[]; show_prices: boolean };
export type FinderOptions = { typologies: string[]; orientations: string[] };
