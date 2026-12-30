import { createFileRoute } from "@tanstack/react-router";
import { Clock, FileText, MapPin, UtensilsCrossed } from "lucide-react";

import { Chip, ChipRow, EmptyState, PageTitle, SkeletonCards, VegMark } from "@/components/app/ui";
import { Button } from "@/components/ui/button";
import { useGuest } from "@/lib/guest-store";
import { asText, pageHead } from "@/lib/route-utils";
import type { Meal } from "@/lib/wedding";

export const Route = createFileRoute("/menu")({
  validateSearch: (s: Record<string, unknown>): { tab?: string } => {
    const tab = asText(s["tab"]);
    return tab ? { tab } : {};
  },
  head: () => pageHead("Menu", "Breakfast and the meals for each day, with vegetarian markers."),
  component: MenuPage,
});

function MealCard({ meal }: { meal: Meal }) {
  const isImage = /\.(png|jpe?g|webp|gif|avif)$/i.test(meal.file_name ?? "");
  return (
    <article className="panel space-y-4 p-5">
      <div>
        {meal.note ? (
          <p className="mb-2 inline-block rounded-full bg-gold px-3 py-1 text-sm font-semibold text-gold-foreground">
            {meal.note}
          </p>
        ) : null}
        <h2 className="text-2xl font-semibold">{meal.title}</h2>
        <div className="mt-1 flex flex-wrap gap-x-5 gap-y-1 text-muted-foreground">
          {meal.time_text ? (
            <span className="flex items-center gap-2">
              <Clock className="h-5 w-5 shrink-0" aria-hidden />
              {meal.time_text}
            </span>
          ) : null}
          {meal.place ? (
            <span className="flex items-center gap-2">
              <MapPin className="h-5 w-5 shrink-0" aria-hidden />
              {meal.place}
            </span>
          ) : null}
        </div>
      </div>
      {meal.courses.map((course) => (
        <div key={course.name}>
          <h3 className="mb-2 border-b border-border pb-1 text-lg font-semibold text-primary">{course.name}</h3>
          <ul className="space-y-2">
            {course.dishes.map((dish) => (
              <li key={dish.name} className="flex items-center gap-3">
                <VegMark veg={dish.veg} />
                <span>{dish.name}</span>
              </li>
            ))}
          </ul>
        </div>
      ))}
      {meal.file_url && isImage ? (
        <a href={meal.file_url} target="_blank" rel="noreferrer" className="block">
          <img src={meal.file_url} alt={`Menu card for ${meal.title}`} loading="lazy" className="w-full rounded-xl border border-border" />
        </a>
      ) : null}
      {meal.file_url && !isImage ? (
        <Button asChild variant="outline">
          <a href={meal.file_url} target="_blank" rel="noreferrer">
            <FileText aria-hidden />
            Open the menu (PDF)
          </a>
        </Button>
      ) : null}
    </article>
  );
}

function MenuPage() {
  const { data } = useGuest();
  const search = Route.useSearch();
  const navigate = Route.useNavigate();
  if (!data) return <SkeletonCards />;
  const tabs = [...new Set(data.meals.map((m) => m.tab))];
  const tab = search.tab && tabs.includes(search.tab) ? search.tab : (tabs[0] ?? "");
  const meals = data.meals.filter((m) => m.tab === tab);

  return (
    <div>
      <PageTitle title="Menu" />
      {tabs.length === 0 ? (
        <EmptyState icon={UtensilsCrossed} text="The menus will be added soon." />
      ) : (
        <>
          <ChipRow>
            {tabs.map((t) => (
              <Chip key={t} active={t === tab} onClick={() => void navigate({ to: ".", search: { tab: t }, replace: true })}>
                {t}
              </Chip>
            ))}
          </ChipRow>
          <div className="mb-4 flex flex-wrap items-center gap-x-6 gap-y-2 text-muted-foreground">
            <span className="flex items-center gap-2">
              <VegMark veg /> Vegetarian
            </span>
            <span className="flex items-center gap-2">
              <VegMark veg={false} /> Non-vegetarian
            </span>
          </div>
          <div className="grid gap-4 lg:grid-cols-2 lg:items-start">
            {meals.map((m) => (
              <MealCard key={m.id} meal={m} />
            ))}
          </div>
        </>
      )}
      {data.settings.allergy_note ? (
        <p className="mt-5 rounded-2xl bg-soft p-4 font-semibold">{data.settings.allergy_note}</p>
      ) : null}
    </div>
  );
}
