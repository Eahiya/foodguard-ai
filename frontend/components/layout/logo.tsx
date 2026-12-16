import Link from "next/link";

/**
 * Brand mark. Uses the placeholder shield until the real logo files are added at
 * public/brand/logo-full.png and logo-shield.png (then swap the src here).
 */
export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <Link href="/" className="flex items-center gap-2 rounded-md" aria-label="FoodGuard AI home">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="/brand/logo-shield.svg" alt="" width={32} height={32} className="size-8" />
      {!compact && (
        <span className="text-navy font-serif text-lg font-semibold whitespace-nowrap dark:text-white">
          FoodGuard <span className="text-leaf-dark dark:text-[#6fd08b]">AI</span>
        </span>
      )}
    </Link>
  );
}
