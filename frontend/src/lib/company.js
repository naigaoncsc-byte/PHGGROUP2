// Central place to edit company contact details / branding
export const COMPANY = {
  name: "Property Hubs Group",
  tagline: "Estate · Advisory · Investment",
  phone: "+91 92094 63396",
  phoneRaw: "919209463396", // for tel: & wa.me
  email: "hello@propertyhubs.com",
  whatsappNumber: "919209463396",
  address: {
    line1: "Shop No. 06, Ramdev Park Building",
    line2: "Parera Nagar, Naigaon East",
    line3: "Vasai, Palghar, Maharashtra",
  },
  rera: "MahaRERA A031242502842",
  cin: "CIN U70102MH2018PTC000000",
};

export const waLink = (message = "") =>
  `https://wa.me/${COMPANY.whatsappNumber}${message ? `?text=${encodeURIComponent(message)}` : ""}`;

export const telLink = () => `tel:+${COMPANY.phoneRaw}`;
