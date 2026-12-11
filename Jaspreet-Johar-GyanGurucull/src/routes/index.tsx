import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowRight, BookOpenCheck, Calculator, CalendarClock, Landmark, Medal } from "lucide-react";
import { HeroCarousel } from "@/components/hero-carousel";
import { Button } from "@/components/ui/button";
import portraitAsset from "@/assets/ca-js-johar-portrait.jpg.asset.json";
import booksAsset from "@/assets/our-publications.png.asset.json";
import rankAsset from "@/assets/rank-holders.png.asset.json";

export const Route = createFileRoute("/")({
  head: () => ({ meta: [
    { title: "Gyan Gurucull | CA, CS & CMA Taxation Coaching" },
    { name: "description", content: "Learn Income Tax and GST with CA J S Johar through clear concepts, doubt sessions and chapter-wise MCQs." },
    { property: "og:title", content: "Gyan Gurucull — Where excellence is a habit" },
    { property: "og:description", content: "Taxation coaching and exam-oriented MCQs for CA Inter, CS Executive and CMA Inter." },
    { property: "og:type", content: "website" }, { name: "twitter:card", content: "summary_large_image" },
  ] }),
  component: HomePage,
});

const services = [
  { icon: Calculator, title: "CA Inter Income Tax", text: "Concept-clear Income Tax with practical questions and exam-oriented MCQs. Learn the smart way from CA J S Johar." },
  { icon: Landmark, title: "CA Inter GST", text: "Master GST with simple explanations, case studies and chapter-wise MCQs. Built for first-attempt success." },
];

function HomePage() {
  return (
    <>
      <HeroCarousel />
      <section className="section-shell py-12 text-center md:py-16">
        <p className="eyebrow">Your success starts here</p>
        <h2 className="mx-auto mt-3 max-w-4xl font-display text-3xl font-bold leading-tight text-navy md:text-5xl">Welcome to Gyan Gurucull: a place where excellence is a <span className="text-primary">habit, not an act.</span></h2>
        <p className="mx-auto mt-4 max-w-2xl text-muted-foreground">Build strong concepts, resolve every doubt, and practise until you feel exam-ready.</p>
        <div className="mt-7 flex flex-col justify-center gap-3 sm:flex-row">
          <Button asChild size="lg"><Link to="/book"><CalendarClock /> Book Doubts Session</Link></Button>
          <Button asChild size="lg" variant="sky"><Link to="/mcqs"><BookOpenCheck /> Solve MCQs</Link></Button>
        </div>
      </section>

      <section className="bg-sky/25 py-14 md:py-20">
        <div className="section-shell">
          <div className="max-w-2xl"><p className="eyebrow">Learn the smart way</p><h2 className="mt-2 font-display text-3xl font-bold text-navy md:text-4xl">Taxation, without the overwhelm.</h2></div>
          <div className="mt-8 grid gap-6 md:grid-cols-2">
            {services.map(({ icon: Icon, title, text }) => <article key={title} className="surface-card card-lift p-7 md:p-8"><div className="flex size-12 items-center justify-center rounded-2xl bg-sky text-primary"><Icon className="size-6" /></div><h3 className="mt-5 font-display text-2xl font-bold text-navy">{title}</h3><p className="mt-3 leading-relaxed text-muted-foreground">{text}</p><Button asChild variant="link" className="mt-4 px-0"><Link to="/mcqs">Explore chapters <ArrowRight /></Link></Button></article>)}
          </div>
        </div>
      </section>

      <section className="section-shell py-14 md:py-20">
        <div className="surface-card grid overflow-hidden md:grid-cols-[.65fr_1.35fr]">
          <div className="max-h-[430px] bg-secondary"><img src={portraitAsset.url} alt="CA J S Johar" className="h-full min-h-[320px] w-full object-cover object-top" /></div>
          <div className="flex flex-col justify-center p-7 md:p-12"><p className="eyebrow">Meet the Guru</p><h2 className="mt-2 font-display text-3xl font-bold text-navy md:text-4xl">CA J S Johar</h2><p className="mt-4 text-lg leading-relaxed text-muted-foreground">A taxation educator and author who believes the right explanation can turn a difficult chapter into a student’s strongest subject.</p><blockquote className="mt-6 border-l-4 border-gold pl-4 font-display text-lg font-semibold text-primary">“I want to be the only hand, you need to hold.”</blockquote></div>
        </div>
      </section>

      <section className="section-shell grid gap-6 pb-4 md:grid-cols-2">
        <article className="surface-card card-lift overflow-hidden"><div className="aspect-[21/9] bg-sky/30"><img src={booksAsset.url} alt="Our taxation publications" className="h-full w-full object-cover" /></div><div className="p-6"><BookOpenCheck className="text-primary" /><h2 className="mt-3 font-display text-2xl font-bold text-navy">Our publications</h2><p className="mt-2 text-muted-foreground">Exam-focused Income Tax and GST books, practical questions and MCQs.</p><Button asChild variant="outline" className="mt-5"><a href={booksAsset.url} target="_blank" rel="noreferrer">View the collection <ArrowRight /></a></Button></div></article>
        <article className="surface-card card-lift overflow-hidden"><div className="aspect-[21/9] bg-sky/30"><img src={rankAsset.url} alt="Gyan Gurucull rank holders" className="h-full w-full object-cover" /></div><div className="p-6"><Medal className="text-gold" /><h2 className="mt-3 font-display text-2xl font-bold text-navy">Results that speak</h2><p className="mt-2 text-muted-foreground">Meet the All India Rank holders whose hard work makes us proud.</p><Button asChild variant="outline" className="mt-5"><a href={rankAsset.url} target="_blank" rel="noreferrer">View rank holders <ArrowRight /></a></Button></div></article>
      </section>
    </>
  );
}
