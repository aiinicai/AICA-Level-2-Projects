import { Countdown } from "./Countdown";
import { CouplePhotos } from "./CouplePhotos";
import { DayChips } from "./DayChips";
import { Logo } from "./ui";

/**
 * The top of the home page. On a phone the couple's photo fills the width, with the names and the day's
 * two events over it and the countdown just below. On a wide screen the words sit in a panel beside the photo.
 */
export function HomeHero() {
  return (
    <section className="lg:grid lg:grid-cols-2 lg:items-stretch lg:gap-6">
      <div className="relative isolate aspect-[5/7] overflow-hidden rounded-[2rem] bg-soft shadow-xl md:mx-auto md:aspect-[4/5] md:max-w-xl lg:order-2 lg:mx-0 lg:aspect-auto lg:min-h-[34rem] lg:w-full lg:max-w-none">
        <CouplePhotos />
        <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/85 via-black/50 to-transparent px-5 pb-5 pt-28 text-white lg:hidden">
          <p className="text-xs font-semibold uppercase tracking-[0.3em] text-white/80">The wedding of</p>
          <h1 className="mt-1 text-4xl font-semibold leading-none min-[400px]:text-[2.6rem] md:text-5xl">Sean &amp; Karen</h1>
          <p className="mb-3 mt-2 text-lg text-white/90">Monday 21 December 2026</p>
          <DayChips onPhoto />
        </div>
      </div>

      <div className="mt-5 lg:hidden">
        <Countdown />
      </div>

      <div className="panel hero-wash hidden flex-col items-center justify-center gap-5 p-10 text-center lg:order-1 lg:flex">
        <Logo kind="script" className="h-28 w-56" />
        <div>
          <p className="text-sm font-semibold uppercase tracking-[0.3em] text-gold-ink">The wedding of</p>
          <h1 className="mt-1 text-6xl font-semibold leading-tight">Sean &amp; Karen</h1>
          <p className="mt-2 text-xl text-muted-foreground">Monday 21 December 2026</p>
        </div>
        <DayChips onPhoto={false} className="justify-center" />
        <Countdown />
      </div>
    </section>
  );
}