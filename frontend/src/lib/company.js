// Central place to edit company contact details / branding
export const COMPANY = {
  name: "Property Hub Group",
  logoUrl: "https://customer-assets-jai6qajn.emergentagent.net/job_hub-real-estate/artifacts/dd0a086414cf7708_Property_Hub_Group_Logo%20%281%29.png",
  tagline: "Estate · Advisory · Investment",
  phone: "+91 92094 63396",
  phoneRaw: "919209463396", // for tel: & wa.me
  email: "info.propertyhubgroup@gmail.com",
  whatsappNumber: "919209463396",
  offices: [
    {
      name: "Naigaon Office",
      line1: "Office No. 03, Woodland Complex Bldg, W-1 Wing",
      line2: "Opp. Don Bosco School, Naigaon East",
      line3: "Maharashtra - 401208",
      phone: "+91 92094 63396",
      phoneRaw: "919209463396",
      mapsUrl: "https://www.google.com/maps/search/?api=1&query=" + encodeURIComponent("Office No. 03, Woodland Complex, W-1 Wing, Opp. Don Bosco School, Naigaon East, Maharashtra 401208"),
    },
    {
      name: "Palghar Office",
      line1: "Office No. 09, Park View Bldg",
      line2: "Near ISKCON Temple, Palghar East",
      line3: "Maharashtra - 401404",
      phone: "+91 92253 90911",
      phoneRaw: "919225390911",
      mapsUrl: "https://www.google.com/maps/search/?api=1&query=" + encodeURIComponent("Office No. 09, Park View Building, Near ISKCON Temple, Palghar East, Maharashtra 401404"),
    },
  ],
  address: {
    line1: "Office No. 03, Woodland Complex Bldg, W-1 Wing",
    line2: "Opp. Don Bosco School, Naigaon East",
    line3: "Maharashtra - 401208",
  },
  rera: "MahaRERA A031242502842",
  cin: "CIN U70102MH2018PTC000000",
};

export const waLink = (message = "") =>
  `https://wa.me/${COMPANY.whatsappNumber}${message ? `?text=${encodeURIComponent(message)}` : ""}`;

export const telLink = () => `tel:+${COMPANY.phoneRaw}`;
