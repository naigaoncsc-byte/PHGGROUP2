import EnquiryForm from "@/components/EnquiryForm";

export default function EnquiryPage() {
  return (
    <div>
      <section className="brand-gradient grain text-white py-20">
        <div className="max-w-7xl mx-auto px-5 lg:px-10">
          <div className="text-[10px] uppercase tracking-[0.32em] text-gold-light mb-4">Enquiry</div>
          <h1 className="font-display text-5xl lg:text-6xl leading-[0.95] max-w-3xl">Tell us what you're looking for.</h1>
          <p className="mt-4 text-white/70 max-w-xl">A dedicated advisor from our Vasai head office will curate a shortlist and call you back within one business hour.</p>
        </div>
      </section>
      <section className="max-w-3xl mx-auto px-5 lg:px-10 py-16 -mt-10 relative z-10">
        <EnquiryForm testIdPrefix="page-enq" />
      </section>
    </div>
  );
}
