import { useState } from "react";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Globe, MapPin, Home, Sparkles, FileText, Layout } from "lucide-react";
import { Toaster } from "sonner";
import Branches from "./website/Branches";
import Flats from "./website/Flats";
import Services from "./website/Services";
import RequiredDocuments from "./website/RequiredDocuments";
import SiteContent from "./website/SiteContent";
import { useAuth } from "@/context/AuthContext";
import { ExportImportBar } from "@/components/ExportImportBar";

const TABS = [
  { key: "site", label: "Site Content", icon: Layout, Comp: SiteContent },
  { key: "flats", label: "Flats", icon: Home, Comp: Flats },
  { key: "branches", label: "Branches", icon: MapPin, Comp: Branches },
  { key: "services", label: "Services", icon: Sparkles, Comp: Services },
  { key: "documents", label: "Documents", icon: FileText, Comp: RequiredDocuments },
];

export default function Website() {
  const { user } = useAuth();
  const [tab, setTab] = useState("site");
  const canEdit = user && ["super_admin", "admin", "manager"].includes(user.role);

  return (
    <div className="space-y-6" data-testid="website-admin-page">
      <Toaster position="top-right" richColors />
      <div>
        <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-2">
          <Globe size={12} /> Website
        </div>
        <h1 className="font-display text-4xl leading-tight">Public Website Control</h1>
        <p className="text-sm text-muted-foreground mt-1">
          Edit everything visible on the public homepage — offices, flats, services, required documents and site copy.
        </p>
      </div>
      <ExportImportBar module="website" label="Website" />

      <Tabs value={tab} onValueChange={setTab} className="w-full">
        <TabsList className="flex flex-wrap h-auto p-1 bg-muted/60">
          {TABS.map((t) => (
            <TabsTrigger key={t.key} value={t.key} className="gap-2" data-testid={`website-tab-${t.key}`}>
              <t.icon size={14} />
              <span className="hidden sm:inline">{t.label}</span>
            </TabsTrigger>
          ))}
        </TabsList>
        {TABS.map((t) => (
          <TabsContent key={t.key} value={t.key} className="mt-6">
            <t.Comp canEdit={canEdit} />
          </TabsContent>
        ))}
      </Tabs>
    </div>
  );
}
