import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Plus, Trash2, ArrowUp, ArrowDown, Receipt } from "lucide-react";
import { fmtInr } from "@/lib/billDownload";

const num = (v) => Number(v) || 0;
export const calcItems = (items) => {
  let gross = 0, disc = 0, tax = 0;
  const rows = (items || []).map((it) => { const line = Math.max(0, num(it.qty || 1) * num(it.rate) - num(it.discount)); const t = (line * num(it.tax_rate)) / 100; gross += num(it.qty || 1) * num(it.rate); disc += num(it.discount); tax += t; return { ...it, amount: line, tax_amount: t, total: line + t }; });
  const subtotal = gross - disc;
  return { rows, gross, discount: disc, subtotal, tax, total: subtotal + tax };
};

/** Itemised charges: add / edit / remove / reorder lines; totals recalculated live and again on the server. */
export function LineItemsEditor({ items, onChange, disabled }) {
  const c = calcItems(items);
  const set = (i, k, v) => onChange(items.map((it, idx) => (idx === i ? { ...it, [k]: v } : it)));
  const move = (i, d) => { const n = [...items]; const j = i + d; if (j < 0 || j >= n.length) return; [n[i], n[j]] = [n[j], n[i]]; onChange(n); };
  return (
    <div className="rounded-xl border border-border bg-card p-4 md:p-5" data-testid="bill-line-items">
      <div className="flex items-center gap-2 mb-3"><Receipt size={15} className="text-brand" /><div className="text-[10px] uppercase tracking-[0.22em] text-brand">Charges / line items</div>
        {!disabled && <Button type="button" size="sm" variant="outline" className="ml-auto" onClick={() => onChange([...items, { description: "", qty: 1, rate: 0, discount: 0, tax_rate: 0 }])} data-testid="bill-item-add"><Plus size={13} className="mr-1" />Add line</Button>}</div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm min-w-[720px]">
          <thead className="text-[10px] uppercase tracking-wider text-muted-foreground"><tr><th className="text-left py-1 pr-2 w-[38%]">Description</th><th className="text-right py-1 px-1">Qty</th><th className="text-right py-1 px-1">Rate (₹)</th><th className="text-right py-1 px-1">Discount (₹)</th><th className="text-right py-1 px-1">Tax %</th><th className="text-right py-1 px-1">Amount</th><th /></tr></thead>
          <tbody>
            {c.rows.map((it, i) => (
              <tr key={i} className="border-t border-border" data-testid={`bill-item-row-${i}`}>
                <td className="py-1 pr-2"><Input value={it.description} disabled={disabled} onChange={(e) => set(i, "description", e.target.value)} placeholder="e.g. Brokerage on sale of Flat 302" data-testid={`bill-item-desc-${i}`} /></td>
                <td className="py-1 px-1"><Input type="number" step="any" className="text-right w-20" value={it.qty} disabled={disabled} onChange={(e) => set(i, "qty", e.target.value)} data-testid={`bill-item-qty-${i}`} /></td>
                <td className="py-1 px-1"><Input type="number" step="any" className="text-right w-28" value={it.rate} disabled={disabled} onChange={(e) => set(i, "rate", e.target.value)} data-testid={`bill-item-rate-${i}`} /></td>
                <td className="py-1 px-1"><Input type="number" step="any" className="text-right w-24" value={it.discount} disabled={disabled} onChange={(e) => set(i, "discount", e.target.value)} data-testid={`bill-item-disc-${i}`} /></td>
                <td className="py-1 px-1"><Input type="number" step="any" className="text-right w-20" value={it.tax_rate} disabled={disabled} onChange={(e) => set(i, "tax_rate", e.target.value)} data-testid={`bill-item-tax-${i}`} /></td>
                <td className="py-1 px-1 text-right font-medium whitespace-nowrap" data-testid={`bill-item-total-${i}`}>{fmtInr(it.total)}</td>
                <td className="py-1 pl-1 whitespace-nowrap">{!disabled && <><button type="button" className="p-1 text-muted-foreground hover:text-foreground" onClick={() => move(i, -1)} data-testid={`bill-item-up-${i}`}><ArrowUp size={13} /></button><button type="button" className="p-1 text-muted-foreground hover:text-foreground" onClick={() => move(i, 1)} data-testid={`bill-item-down-${i}`}><ArrowDown size={13} /></button><button type="button" className="p-1 text-muted-foreground hover:text-destructive" onClick={() => onChange(items.filter((_, idx) => idx !== i))} data-testid={`bill-item-remove-${i}`}><Trash2 size={13} /></button></>}</td>
              </tr>))}
            {items.length === 0 && <tr><td colSpan={7} className="py-4 text-center text-xs text-muted-foreground">No line items — the classic brokerage / documentation / other charges below are used instead. Add a line to switch to itemised billing.</td></tr>}
          </tbody>
        </table>
      </div>
      {items.length > 0 && <div className="mt-3 ml-auto max-w-xs text-sm space-y-1" data-testid="bill-items-totals">
        <div className="flex justify-between"><span className="text-muted-foreground">Subtotal (after discounts)</span><span>{fmtInr(c.subtotal)}</span></div>
        <div className="flex justify-between"><span className="text-muted-foreground">Tax / GST</span><span>{fmtInr(c.tax)}</span></div>
        <div className="flex justify-between font-display text-lg text-brand border-t border-border pt-1"><span>Total</span><span data-testid="bill-items-grand">{fmtInr(c.total)}</span></div>
      </div>}
    </div>
  );
}
