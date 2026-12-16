import { api } from "@/lib/api";
import { toast } from "sonner";

const fileName = (billNo, ext) => `Sale_Invoice_${(billNo || "bill").replace(/\//g, "-")}.${ext}`;

export async function downloadBill(bill, format = "pdf") {
  try {
    const res = await api.get(`/bills/${bill.id}/${format}`, { responseType: "blob" });
    const url = URL.createObjectURL(res.data);
    const a = document.createElement("a"); a.href = url; a.download = fileName(bill.bill_no, format); a.click();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
    return true;
  } catch (e) {
    let detail = e.response?.data?.detail;
    if (e.response?.data instanceof Blob) { try { detail = JSON.parse(await e.response.data.text()).detail; } catch { /* ignore */ } }
    if (detail?.code === "verification_required") { toast.error(detail.message); return "verification_required"; }
    toast.error(typeof detail === "string" ? detail : "Download failed");
    return false;
  }
}

export async function openBillPdf(bill, print = false) {
  try {
    const res = await api.get(`/bills/${bill.id}/pdf`, { responseType: "blob" });
    const url = URL.createObjectURL(res.data);
    const w = window.open(url, "_blank");
    if (print && w) setTimeout(() => w.print(), 1200);
    return true;
  } catch (e) {
    let detail = e.response?.data?.detail;
    if (e.response?.data instanceof Blob) { try { detail = JSON.parse(await e.response.data.text()).detail; } catch { /* ignore */ } }
    toast.error(detail?.message || (typeof detail === "string" ? detail : "Could not open PDF"));
    return detail?.code === "verification_required" ? "verification_required" : false;
  }
}

export const fmtInr = (v) => `₹ ${(Number(v) || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
export const maskAccount = (v) => { const s = String(v || ""); return s.length > 4 ? "•".repeat(s.length - 4) + s.slice(-4) : s; };
