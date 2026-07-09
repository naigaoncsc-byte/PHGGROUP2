import { Award, Building2, Handshake, Users } from "lucide-react";

export default function About() {
  return (
    <div>
      <section className="brand-gradient grain text-white py-24 lg:py-32">
        <div className="max-w-7xl mx-auto px-5 lg:px-10 grid lg:grid-cols-2 gap-14 items-center">
          <div>
            <div className="text-[10px] uppercase tracking-[0.32em] text-gold-light mb-4">Our Story</div>
            <h1 className="font-display text-5xl lg:text-6xl leading-[0.95]">Twelve years. Twelve branches. One obsession — <span className="italic text-gold-light">the right address.</span></h1>
            <p className="mt-6 text-white/75 max-w-lg leading-relaxed">Property Hubs Group was founded in 2012 with a simple conviction: that a home, an office, or an investment deserves more than a transactional broker — it deserves an advisor.</p>
          </div>
          <img src="https://images.unsplash.com/photo-1714974528718-b3b52f91c334?crop=entropy&cs=srgb&fm=jpg&ixid=M3w3NDk1NzZ8MHwxfHNlYXJjaHwzfHxidXNpbmVzcyUyMHBlb3BsZSUyMGNvcnBvcmF0ZSUyMG1lZXRpbmclMjBtb2Rlcm58ZW58MHx8fHwxNzgzMDgxNTgzfDA&ixlib=rb-4.1.0&q=85" alt="" className="rounded-xl aspect-[4/5] object-cover" />
        </div>
      </section>

      <section className="max-w-7xl mx-auto px-5 lg:px-10 py-24 grid md:grid-cols-4 gap-6">
        {[
          { icon: Building2, n: "1,200+", l: "Homes closed" },
          { icon: Users, n: "18,000+", l: "Advised families" },
          { icon: Handshake, n: "12", l: "Branches PAN India" },
          { icon: Award, n: "36", l: "Industry awards" },
        ].map(({ icon: Icon, n, l }) => (
          <div key={l} className="rounded-xl border border-border p-6 bg-card">
            <Icon className="text-brand mb-3" size={22} />
            <div className="font-display text-3xl">{n}</div>
            <div className="text-xs uppercase tracking-[0.24em] text-muted-foreground mt-1">{l}</div>
          </div>
        ))}
      </section>

      <section className="bg-[hsl(var(--muted))] py-24">
        <div className="max-w-4xl mx-auto px-5 lg:px-10 text-center">
          <div className="text-[10px] uppercase tracking-[0.32em] text-brand mb-4">Our Philosophy</div>
          <h2 className="font-display text-4xl lg:text-5xl leading-tight">"Every square foot has a story. Our job is to make sure it becomes yours."</h2>
          <p className="mt-6 text-muted-foreground max-w-2xl mx-auto leading-relaxed">We reject the volume game. Every advisor at Property Hubs Group is trained to spend more time understanding you than showing you listings. It's why 62% of our transactions come from repeat clients.</p>
        </div>
      </section>
    </div>
  );
}
