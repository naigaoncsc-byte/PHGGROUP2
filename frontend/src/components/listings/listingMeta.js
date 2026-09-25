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

export const SALE_RANGES = [
  { value: "all", label: "Any budget" },
  { value: "0-2500000", label: "Under ₹25 L" }, { value: "2500000-5000000", label: "₹25 L – ₹50 L" },
  { value: "5000000-10000000", label: "₹50 L – ₹1 Cr" }, { value: "10000000-25000000", label: "₹1 Cr – ₹2.5 Cr" },
  { value: "25000000-", label: "Above ₹2.5 Cr" },
];
export const RENT_RANGES = [
  { value: "all", label: "Any rent" },
  { value: "0-15000", label: "Under ₹15,000" }, { value: "15000-30000", label: "₹15,000 – ₹30,000" },
  { value: "30000-60000", label: "₹30,000 – ₹60,000" }, { value: "60000-100000", label: "₹60,000 – ₹1 L" },
  { value: "100000-", label: "Above ₹1 L" },
];

export const FALLBACK_IMG = "https://images.pexels.com/photos/29334668/pexels-photo-29334668.png?auto=compress&cs=tinysrgb&dpr=2&h=650&w=940";

export const toYoutubeEmbed = (url) => {
  if (!url) return "";
  const m = url.match(/(?:youtube\.com\/(?:watch\?v=|shorts\/|embed\/)|youtu\.be\/)([\w-]{6,})/);
  return m ? `https://www.youtube.com/embed/${m[1]}` : "";
};
