import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Checkbox } from "@/components/ui/checkbox";
import { Plus, Trash2, CheckCircle2 } from "lucide-react";
import { toast, Toaster } from "sonner";

export default function AdminTodos() {
  const [items, setItems] = useState([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const { data } = await api.get("/todos");
    setItems(data);
  };
  useEffect(() => { load(); }, []);

  const add = async (e) => {
    e.preventDefault();
    if (!text.trim()) return;
    setBusy(true);
    try {
      await api.post("/todos", { text: text.trim() });
      setText("");
      load();
    } finally { setBusy(false); }
  };

  const toggle = async (t) => {
    await api.patch(`/todos/${t.id}/toggle`);
    load();
  };

  const del = async (t) => {
    await api.delete(`/todos/${t.id}`);
    toast.success("Removed");
    load();
  };

  const openCount = items.filter(t => !t.done).length;
  const doneCount = items.length - openCount;

  return (
    <div className="space-y-6 max-w-2xl mx-auto w-full">
      <Toaster richColors position="top-right" />
      <div>
        <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-2"><CheckCircle2 size={12} />Productivity</div>
        <h1 className="font-display text-4xl leading-tight">My To-Do List</h1>
        <p className="text-sm text-muted-foreground mt-1">Personal quick list — {openCount} open · {doneCount} done. Only you can see this.</p>
      </div>

      <form onSubmit={add} className="flex gap-2">
        <Input placeholder="What needs to be done?" value={text} onChange={(e) => setText(e.target.value)} data-testid="todo-input" className="flex-1" />
        <Button type="submit" disabled={busy || !text.trim()} className="bg-brand text-white hover:bg-brand-600" data-testid="add-todo-btn"><Plus size={14} className="mr-1" />Add</Button>
      </form>

      <div className="rounded-xl border border-border bg-card p-4">
        {items.length === 0 ? (
          <div className="text-center py-14 text-muted-foreground text-sm">Your list is empty. Type above and hit Add.</div>
        ) : (
          <ul className="space-y-1.5">
            {items.map((t) => (
              <li key={t.id} className={`rounded-md p-2.5 flex items-center gap-3 hover:bg-muted/40 group ${t.done ? "opacity-60" : ""}`} data-testid={`todo-${t.id}`}>
                <Checkbox checked={t.done} onCheckedChange={() => toggle(t)} data-testid={`todo-toggle-${t.id}`} />
                <span className={`flex-1 text-sm ${t.done ? "line-through text-muted-foreground" : ""}`}>{t.text}</span>
                <Button variant="ghost" size="sm" onClick={() => del(t)} className="opacity-0 group-hover:opacity-100" data-testid={`del-todo-${t.id}`}><Trash2 size={13} className="text-destructive" /></Button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
