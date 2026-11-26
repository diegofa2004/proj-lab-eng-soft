import Link from "next/link";

import {
  getBackendUrl,
  getBookAccessHeaders,
  getOptionalCurrentUser,
  getUserFavoriteBookIds,
  type BookSearchResult,
} from "@/app/lib/books";
import { GUEST_NAV_LINKS, SIGNED_NAV_LINKS } from "@/app/lib/navigation";
import { card, pageBody, pageContainer } from "@/app/lib/ui";
import BookResultCard from "@/components/books/book-result-card";
import SiteFooter from "@/components/layout/site-footer";
import SiteHeader from "@/components/layout/site-header";

type Ranking = "popular" | "top-rated";

export default async function RankedBooksPage({ ranking }: { ranking: Ranking }) {
  const currentUser = await getOptionalCurrentUser();
  const [response, favoriteIds] = await Promise.all([
    fetch(`${getBackendUrl()}/v2/books/rankings/${ranking}`, { cache: "no-store", headers: await getBookAccessHeaders() })
      .then(async (result) => {
        if (!result.ok) return null;
        const data: unknown = await result.json();
        return Array.isArray(data) ? (data as BookSearchResult[]).slice(0, 30) : null;
      })
      .catch(() => null),
    currentUser ? getUserFavoriteBookIds() : Promise.resolve(new Set<number>()),
  ]);
  const popular = ranking === "popular";
  const title = popular ? "Popular books." : "Top rated books.";
  const description = popular
    ? "The 30 most-read books in the LivrUSP catalog."
    : "The 30 books with the highest reader ratings in the LivrUSP catalog.";
  const navLinks = currentUser ? SIGNED_NAV_LINKS : GUEST_NAV_LINKS;

  return (
    <div className={pageBody}>
      <div className={pageContainer}>
        <SiteHeader activeHref={`/${ranking}`} currentUser={currentUser} />
        <main className="space-y-8 pt-4 pb-16 sm:pt-8 sm:pb-20">
          <div className="livrusp-unframed livrusp-theme-heading">
            <p className="font-mono text-[11px] uppercase tracking-wider text-[#556B45]">
              {popular ? "Reader favorites" : "Reader ratings"}
            </p>
            <h1 className="mt-3 font-serif text-5xl leading-[0.98] font-normal tracking-tight text-black sm:text-6xl md:text-7xl">
              {title}
            </h1>
            <p className="mt-4 max-w-xl text-sm leading-relaxed text-black/60 sm:text-base">
              {description}
            </p>
          </div>

          {response === null ? (
            <section className={`${card} p-8 text-center`} role="alert">
              <h2 className="font-serif text-3xl text-black">Books could not load</h2>
              <p className="mt-3 text-sm text-black/65">Please try again in a moment.</p>
              <Link className="mt-5 inline-flex font-semibold text-[#1E2E4F] underline" href={`/${ranking}`}>
                Try again
              </Link>
            </section>
          ) : response.length === 0 ? (
            <section className={`${card} p-8 text-center`}>
              <h2 className="font-serif text-3xl text-black">No books yet</h2>
              <p className="mt-3 text-sm text-black/65">Check back when books are available.</p>
            </section>
          ) : (
            <section aria-label={popular ? "Popular books" : "Top rated books"} className="min-w-0 p-5 sm:p-8">
              <p className="mb-5 font-mono text-xs text-[#556B45]">
                Showing {response.length} {response.length === 1 ? "book" : "books"}
              </p>
              <ul className="grid gap-5 sm:grid-cols-2">
                {response.map((book) => (
                  <BookResultCard
                    book={book}
                    isFavorite={favoriteIds.has(book.id_livro)}
                    key={book.id_livro}
                    showFavoriteButton={Boolean(currentUser)}
                  />
                ))}
              </ul>
            </section>
          )}
        </main>
        <SiteFooter links={navLinks} />
      </div>
    </div>
  );
}
