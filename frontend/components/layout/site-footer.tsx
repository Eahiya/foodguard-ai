import Link from "next/link";

export function SiteFooter() {
  return (
    <footer className="mt-16 border-t border-line bg-card">
      <div className="mx-auto flex max-w-7xl flex-col gap-3 px-4 py-6 text-sm text-muted sm:flex-row sm:items-center sm:justify-between sm:px-6">
        <p>
          FoodGuard AI is an early-warning aid that complements, and does not replace, FAO GIEWS
          and WFP market monitoring.
        </p>
        <p className="flex gap-4">
          <Link href="/about#data" className="underline-offset-2 hover:underline">
            Data sources &amp; licences
          </Link>
          <Link href="/about" className="underline-offset-2 hover:underline">
            About
          </Link>
        </p>
      </div>
    </footer>
  );
}
