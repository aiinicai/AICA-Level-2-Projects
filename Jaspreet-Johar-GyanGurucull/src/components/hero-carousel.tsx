import { useCallback, useEffect, useState } from "react";
import useEmblaCarousel from "embla-carousel-react";
import { ArrowRight, ChevronLeft, ChevronRight } from "lucide-react";
import { Link } from "@tanstack/react-router";
import { Button } from "@/components/ui/button";
import rankAsset from "@/assets/rank-holders.png.asset.json";
import booksAsset from "@/assets/our-publications.png.asset.json";
import socialAsset from "@/assets/social-platforms.png.asset.json";
import portraitAsset from "@/assets/ca-js-johar-portrait.jpg.asset.json";
import logoAsset from "@/assets/gyan-gurucull-logo.jpeg.asset.json";

const images = [
  { src: rankAsset.url, alt: "Gyan Gurucull All India Rank holders" },
  { src: booksAsset.url, alt: "Gyan Gurucull taxation publications" },
  { src: socialAsset.url, alt: "Gyan Gurucull social media platforms" },
];

export function HeroCarousel() {
  const [emblaRef, embla] = useEmblaCarousel({ loop: true, align: "start" });
  const [selected, setSelected] = useState(0);
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    if (!embla) return;
    const update = () => setSelected(embla.selectedScrollSnap());
    embla.on("select", update);
    update();
    return () => { embla.off("select", update); };
  }, [embla]);

  useEffect(() => {
    if (!embla || paused) return;
    const timer = window.setInterval(() => embla.scrollNext(), 5000);
    return () => window.clearInterval(timer);
  }, [embla, paused]);

  const scrollTo = useCallback((index: number) => embla?.scrollTo(index), [embla]);

  return (
    <section aria-label="Gyan Gurucull highlights" className="relative overflow-hidden border-b border-primary/10 bg-sky/35" onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)} onFocus={() => setPaused(true)} onBlur={() => setPaused(false)}>
      <div className="overflow-hidden" ref={emblaRef}>
        <div className="flex">
          <div className="min-w-0 flex-[0_0_100%]">
            <div className="bg-hero-pattern section-shell grid min-h-[440px] items-center gap-6 py-10 md:min-h-[520px] md:grid-cols-[1.15fr_.85fr] md:py-12">
              <div className="animate-enter-up relative z-10 text-center md:text-left">
                <img src={logoAsset.url} alt="Gyan Gurucull" className="mx-auto h-20 w-auto max-w-full object-contain md:mx-0 md:h-24" />
                <p className="eyebrow mt-6">Taxation coaching, made clear</p>
                <h1 className="mt-3 font-display text-4xl font-bold leading-tight tracking-tight text-navy sm:text-5xl lg:text-6xl">Where excellence is a <span className="text-primary">habit.</span></h1>
                <p className="mx-auto mt-5 max-w-xl text-base leading-relaxed text-muted-foreground md:mx-0 md:text-lg">CA Inter, CS Executive & CMA Inter preparation with concepts that click and practice that counts.</p>
                <Button asChild variant="gold" size="lg" className="mt-7"><Link to="/mcqs">Start practising <ArrowRight /></Link></Button>
              </div>
              <div className="relative mx-auto h-full max-h-[430px] w-full max-w-sm overflow-hidden rounded-3xl border-4 border-background shadow-2xl md:max-w-none">
                <img src={portraitAsset.url} alt="CA J S Johar, founder of Gyan Gurucull" className="h-full min-h-[300px] w-full object-cover object-top" />
                <div className="absolute inset-x-0 bottom-0 bg-navy/90 p-4 text-center text-primary-foreground backdrop-blur-sm"><p className="font-display font-bold">CA J S Johar</p><p className="text-xs text-primary-foreground/75">Mentor • Author • Taxation Educator</p></div>
              </div>
            </div>
          </div>
          {images.map((image) => (
            <div key={image.src} className="min-w-0 flex-[0_0_100%] bg-sky/30 p-2 sm:p-4 md:p-6">
              <div className="mx-auto aspect-[16/10] max-w-7xl overflow-hidden rounded-2xl bg-sky/25 md:aspect-[21/9]">
                <img src={image.src} alt={image.alt} className="h-full w-full object-contain md:object-cover" loading="lazy" />
              </div>
            </div>
          ))}
        </div>
      </div>
      <button type="button" onClick={() => embla?.scrollPrev()} className="absolute left-3 top-1/2 flex size-11 -translate-y-1/2 items-center justify-center rounded-full border border-primary/20 bg-background/85 text-primary shadow-lg backdrop-blur hover:bg-background md:left-6" aria-label="Previous slide"><ChevronLeft /></button>
      <button type="button" onClick={() => embla?.scrollNext()} className="absolute right-3 top-1/2 flex size-11 -translate-y-1/2 items-center justify-center rounded-full border border-primary/20 bg-background/85 text-primary shadow-lg backdrop-blur hover:bg-background md:right-6" aria-label="Next slide"><ChevronRight /></button>
      <div className="absolute bottom-4 left-1/2 flex -translate-x-1/2 gap-2 rounded-full bg-background/80 px-3 py-2 backdrop-blur">
        {[0, 1, 2, 3].map((index) => <button key={index} type="button" onClick={() => scrollTo(index)} className={`h-2.5 rounded-full transition-all ${selected === index ? "w-7 bg-primary" : "w-2.5 bg-primary/25"}`} aria-label={`Go to slide ${index + 1}`} aria-current={selected === index} />)}
      </div>
    </section>
  );
}
