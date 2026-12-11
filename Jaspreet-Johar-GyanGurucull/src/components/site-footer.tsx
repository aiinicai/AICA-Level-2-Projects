import { Link } from "@tanstack/react-router";
import { Facebook, Instagram, MessageCircle, Twitter, Youtube } from "lucide-react";
import logoAsset from "@/assets/gyan-gurucull-logo.jpeg.asset.json";
import { siteConfig } from "@/lib/site-config";

export function SiteFooter() {
  const whatsapp = `https://wa.me/${siteConfig.whatsappNumber}?text=${encodeURIComponent(siteConfig.whatsappMessage)}`;
  return (
    <>
      <footer className="mt-20 bg-navy text-primary-foreground">
        <div className="section-shell grid gap-10 py-12 md:grid-cols-[1.5fr_1fr_1fr]">
          <div>
            <div className="inline-flex rounded-xl bg-background p-2"><img src={logoAsset.url} alt="Gyan Gurucull" className="h-14 w-auto max-w-[250px] object-contain" /></div>
            <p className="mt-4 font-display text-lg font-semibold">An Initiative by CA J S Johar</p>
            <p className="mt-2 max-w-md text-sm leading-relaxed text-primary-foreground/70">Concept-clear taxation learning, practical questions, and exam-oriented MCQs for ambitious commerce students.</p>
          </div>
          <div>
            <h2 className="font-display text-sm font-bold uppercase tracking-widest text-gold">Explore</h2>
            <div className="mt-4 flex flex-col items-start gap-3 text-sm">
              <Link to="/mcqs" className="hover:text-gold">Chapter-wise MCQs</Link>
              <Link to="/book" className="hover:text-gold">Book a doubt session</Link>
              <Link to="/subscribe" className="hover:text-gold">Free updates</Link>
              <Link to="/login" className="hover:text-gold">Student login</Link>
            </div>
          </div>
          <div>
            <h2 className="font-display text-sm font-bold uppercase tracking-widest text-gold">Stay connected</h2>
            <div className="mt-4 flex gap-2">
              <a className="flex size-11 items-center justify-center rounded-xl bg-primary-foreground/10 hover:bg-primary-foreground/20" href={siteConfig.social.youtube} target="_blank" rel="noreferrer" aria-label="YouTube"><Youtube /></a>
              <a className="flex size-11 items-center justify-center rounded-xl bg-primary-foreground/10 hover:bg-primary-foreground/20" href={siteConfig.social.instagram} target="_blank" rel="noreferrer" aria-label="Instagram"><Instagram /></a>
              <a className="flex size-11 items-center justify-center rounded-xl bg-primary-foreground/10 hover:bg-primary-foreground/20" href={siteConfig.social.facebook} target="_blank" rel="noreferrer" aria-label="Facebook"><Facebook /></a>
              <a className="flex size-11 items-center justify-center rounded-xl bg-primary-foreground/10 hover:bg-primary-foreground/20" href={siteConfig.social.twitter} target="_blank" rel="noreferrer" aria-label="Twitter"><Twitter /></a>
            </div>
          </div>
        </div>
        <div className="border-t border-primary-foreground/10 py-5 text-center text-xs text-primary-foreground/60">© {new Date().getFullYear()} Gyan Gurucull. Learn with clarity. Grow with confidence.</div>
      </footer>
      <a href={whatsapp} target="_blank" rel="noreferrer" className="fixed bottom-5 right-4 z-50 flex min-h-12 items-center gap-2 rounded-full bg-navy px-4 text-sm font-semibold text-primary-foreground shadow-xl transition-transform hover:-translate-y-1 md:bottom-7 md:right-7" aria-label="Chat with Gyan Gurucull on WhatsApp">
        <MessageCircle className="size-5 text-gold" /> <span className="hidden sm:inline">How can I help you?</span><span className="sm:hidden">Help</span>
      </a>
    </>
  );
}
