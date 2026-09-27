export const LISTING_TYPES = [
  { value: "flat", label: "Flat" }, { value: "shop", label: "Shop" }, { value: "bungalow", label: "Bungalow" },
  { value: "plot", label: "Plot" }, { value: "office", label: "Office" }, { value: "other", label: "Other" },
];
export const TYPE_LABEL = Object.fromEntries(LISTING_TYPES.map((t) => [t.value, t.label]));

export const FURNISHING = [
  { value: "unfurnished", label: "Unfurnished" }, { value: "semi_furnished", label: "Semi-furnished" }, { value: "fully_furnished", label: "Fully furnished" },
];
export const POSSESSION = [
  { value: "ready_to_move", label: "Ready to move" }, { value: "under_construction", label: "Under construction" }, { value: "new_launch", label: "New launch" },
];
export const labelOf = (list, v) => list.find((x) => x.value === v)?.label || "";

export const STATUS_META = {
  draft: { label: "Draft", chip: "bg-slate-100 text-slate-700 border-slate-200" },
  published: { label: "Published", chip: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  unpublished: { label: "Unpublished", chip: "bg-amber-50 text-amber-700 border-amber-200" },
  archived: { label: "Archived", chip: "bg-red-50 text-red-700 border-red-200" },
};

export const EMPTY_LISTING = {
  title: "", property_type: "flat", purpose: "sale", project_name: "", builder_name: "", address: "", location: "", city: "",
  carpet_area: "", configuration: "", floor: "", total_floors: "", furnishing: "", parking: "", possession_status: "",
  description: "", amenities: [], photos: [], video_link: "", price: "", maintenance_charges: "", rera_number: "", featured: false,
};

export const CONFIGURATIONS = [
  { value: "all", label: "Any configuration" },
  { value: "1rk", label: "1 RK" }, { value: "1bhk", label: "1 BHK" }, { value: "2bhk", label: "2 BHK" },
  { value: "3bhk", label: "3 BHK" }, { value: "4bhk", label: "4+ BHK" },
];
export const CONFIG_SUGGESTIONS = ["1 RK", "1 BHK", "1.5 BHK", "2 BHK", "2.5 BHK", "3 BHK", "3.5 BHK", "4 BHK", "5 BHK", "Shop", "Office", "Plot"];

const L = 100000, CR = 10000000;
const range = (lo, hi, label) => ({ value: `${lo}-${hi ?? ""}`, label });
export const SALE_RANGES = [
  { value: "all", label: "Any budget" },
  range(0, 10 * L, "Under ₹10 L"), range(10 * L, 20 * L, "₹10 L – ₹20 L"), range(20 * L, 30 * L, "₹20 L – ₹30 L"),
  range(30 * L, 40 * L, "₹30 L – ₹40 L"), range(40 * L, 50 * L, "₹40 L – ₹50 L"), range(50 * L, 75 * L, "₹50 L – ₹75 L"),
  range(75 * L, CR, "₹75 L – ₹1 Cr"), range(CR, 1.5 * CR, "₹1 Cr – ₹1.5 Cr"), range(1.5 * CR, 2 * CR, "₹1.5 Cr – ₹2 Cr"),
  range(2 * CR, 3 * CR, "₹2 Cr – ₹3 Cr"), range(3 * CR, 5 * CR, "₹3 Cr – ₹5 Cr"), range(5 * CR, null, "Above ₹5 Cr"),
];
export const RENT_RANGES = [
  { value: "all", label: "Any rent" },
  range(0, 10000, "Under ₹10,000"), range(10000, 20000, "₹10,000 – ₹20,000"), range(20000, 30000, "₹20,000 – ₹30,000"),
  range(30000, 50000, "₹30,000 – ₹50,000"), range(50000, 75000, "₹50,000 – ₹75,000"), range(75000, L, "₹75,000 – ₹1 L"),
  range(L, 2 * L, "₹1 L – ₹2 L"), range(2 * L, null, "Above ₹2 L"),
];

export const FALLBACK_IMG = "https://images.pexels.com/photos/29334668/pexels-photo-29334668.png?auto=compress&cs=tinysrgb&dpr=2&h=650&w=940";

export const toYoutubeEmbed = (url) => {
  if (!url) return "";
  const m = url.match(/(?:youtube\.com\/(?:watch\?v=|shorts\/|embed\/)|youtu\.be\/)([\w-]{6,})/);
  return m ? `https://www.youtube.com/embed/${m[1]}` : "";
};
