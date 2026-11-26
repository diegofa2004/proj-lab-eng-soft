import type { Metadata } from "next";
import Link from "next/link";
import { cookies } from "next/headers";

import { getBackendUrl, type BookSearchResult, type SearchParamsRecord } from "@/app/lib/books";
import { SIGNED_NAV_LINKS } from "@/app/lib/navigation";
import { requireUserProfile } from "@/app/lib/profile";
import { accessTokenCookieName } from "@/app/lib/session";
import { pageBody, pageContainer, primaryPill, secondaryPill } from "@/app/lib/ui";
import BookResultCard from "@/components/books/book-result-card";
import SiteFooter from "@/components/layout/site-footer";
import SiteHeader from "@/components/layout/site-header";

export const metadata: Metadata = { title: "Premium Discovery · LivrUSP" };

type RankedBook = { book: BookSearchResult; reason: string; similarity: number };
type Theme = { slug: string; title: string; description: string };

class DiscoveryApiError extends Error {
  constructor(readonly status: number) {
    super(`Discovery API returned ${status}`);
  }
}

async function readApi<T>(path: string, token: string): Promise<T> {
  const response = await fetch(`${getBackendUrl()}${path}`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  });
  if (!response.ok) {
    throw new DiscoveryApiError(response.status);
  }
  return (await response.json()) as T;
}

function ResultList({ title, results }: { title?: string; results: RankedBook[] }) {
  return (
    <section className="space-y-5">
      {title ? (
        <div className="livrusp-theme-heading flex w-fit max-w-full min-w-0 flex-wrap items-end gap-x-5 gap-y-2">
          <h2 className="min-w-0 break-words font-serif text-3xl text-black sm:text-4xl [overflow-wrap:anywhere]">{title}</h2>
          <p className="shrink-0 font-mono text-xs text-black/65">{results.length} books</p>
        </div>
      ) : null}
      {results.length ? (
        <ul className="grid gap-4 lg:grid-cols-2">
          {results.map(({ book, reason }) => (
            <BookResultCard
              book={book}
              key={book.id_livro}
              recommendationReason={reason}
            />
          ))}
        </ul>
      ) : (
        <p className="livrusp-local-surface rounded-2xl border border-[#1E2E4F]/10 bg-white/65 p-5 text-sm text-black/60">
          No clearly related books found. Try another search.
        </p>
      )}
    </section>
  );
}

export default async function PremiumDiscoveryPage({
  searchParams,
}: {
  searchParams: Promise<SearchParamsRecord>;
}) {
  const [profile, params] = await Promise.all([requireUserProfile(), searchParams]);
  const query = typeof params.q === "string" ? params.q.trim() : "";
  const selectedTheme = typeof params.theme === "string" ? params.theme : "";
  const isPremium = profile.is_premium || profile.is_admin;
  const token = (await cookies()).get(accessTokenCookieName)?.value ?? "";

  let themes: Theme[] = [];
  let recommendations: RankedBook[] = [];
  let searchResults: RankedBook[] | null = null;
  let searchError = false;
  let themeResults: RankedBook[] | null = null;
  let themeError = false;
  let recommendationMessage: string | null = null;
  let discoveryUnavailable = false;
  let discoveryErrorStatus: number | null = null;

  if (isPremium) {
    try {
      themes = await readApi<Theme[]>("/v2/premium/discovery/themes", token);
      const requests: Promise<void>[] = [
        readApi<{ results: RankedBook[]; message?: string | null; personalization_status: string }>(
          "/v2/premium/discovery/recommendations",
          token,
        ).then((data) => {
          recommendations = data.results;
          recommendationMessage = data.message ?? null;
        }),
      ];
      if (query) {
        requests.push(
          readApi<{ results: RankedBook[] }>(
            `/v2/premium/discovery/search?q=${encodeURIComponent(query)}`,
            token,
          ).then((data) => {
            searchResults = data.results;
          }).catch(() => {
            searchError = true;
          }),
        );
      }
      if (selectedTheme) {
        requests.push(
          readApi<{ results: RankedBook[] }>(
            `/v2/premium/discovery/themes/${encodeURIComponent(selectedTheme)}/books`,
            token,
          ).then((data) => {
            themeResults = data.results;
          }).catch(() => {
            themeError = true;
          }),
        );
      }
      await Promise.all(requests);
    } catch (error) {
      discoveryUnavailable = true;
      discoveryErrorStatus = error instanceof DiscoveryApiError ? error.status : null;
    }
  }

  const retryParams = new URLSearchParams();
  if (query) retryParams.set("q", query);
  if (selectedTheme) retryParams.set("theme", selectedTheme);
  const retryHref = `/premium/discover${retryParams.size ? `?${retryParams.toString()}` : ""}`;
  const discoveryErrorCopy =
    discoveryErrorStatus === 500
      ? "Discovery hit an internal error while preparing results. Retry, and check the backend logs if it continues."
      : discoveryErrorStatus === 403
        ? "Your account does not currently have Premium discovery access. Refresh your membership status or visit the subscription page."
        : discoveryErrorStatus === 503
          ? "The local recommendation model is not ready. Check the recommender and recommender-model services, then retry."
          : "Discovery is temporarily unavailable. Check the backend and recommender service, then retry.";

  return (
    <div className={pageBody}>
      <div className={pageContainer}>
        <SiteHeader
          activeHref="/premium/discover"
          currentUser={{
            username: profile.nome_perfil,
            is_admin: profile.is_admin,
            id_avatar: profile.id_avatar,
            id_icone: profile.id_icone,
            profile_ring: profile.profile_ring,
            profile_avatar: profile.profile_avatar,
            nivel: profile.nivel,
          }}
        />

        <main className="space-y-12 pt-5 pb-16 sm:pt-9 sm:pb-20">
          {!isPremium ? (
            <section className="livrusp-unframed livrusp-theme-heading max-w-3xl">
              <p className="font-mono text-[11px] uppercase tracking-wider text-[#556B45]">
                LivrUSP Premium
              </p>
              <h1 className="mt-3 font-serif text-5xl leading-[0.98] font-normal tracking-tight text-black sm:text-6xl md:text-7xl">
                Find your next read.
              </h1>
              <p className="mt-4 max-w-2xl text-sm leading-relaxed text-black/65 sm:text-base">
                Explore books by mood and ideas, browse hand-picked themes, or get recommendations shaped by your reading.
              </p>
            </section>
          ) : null}

          {!isPremium ? (
            <section className="livrusp-dark-panel rounded-3xl bg-[#1E2E4F] p-7 text-white sm:p-10">
              <p className="font-mono text-xs uppercase tracking-wider text-[#D9E1F1]/70">A more personal way to discover</p>
              <h2 className="mt-3 max-w-2xl font-serif text-4xl sm:text-5xl">Discovery made for Premium readers.</h2>
              <p className="mt-4 max-w-xl text-sm leading-relaxed text-white/75">Search by mood and topic, explore themed shelves, and receive recommendations based on the books you enjoy.</p>
              <Link
                className={`${primaryPill} mt-7 bg-[#15223B] text-white hover:bg-[#15223B] hover:scale-[1.03] hover:shadow-lg`}
                href="/subscription"
              >
                Explore Premium
              </Link>
            </section>
          ) : (
            <>
              {discoveryUnavailable ? (
                <p role="status" className="rounded-2xl border border-[#1E2E4F]/15 bg-white/75 p-5 text-sm text-black/70">
                  {discoveryErrorCopy}{" "}
                  <Link className="font-semibold text-[#1E2E4F] underline underline-offset-4" href={retryHref}>Retry discovery</Link>
                </p>
              ) : null}

              <section className="livrusp-unframed space-y-4">
                <div className="livrusp-theme-heading w-fit max-w-full">
                  <p className="font-mono text-[11px] uppercase tracking-wider text-[#556B45]">Semantic search</p>
                  <h1 className="sr-only">Discover books</h1>
                  <h2 className="mt-2 font-serif text-3xl text-black sm:text-4xl">Search by mood, setting, or idea.</h2>
                </div>
                <form action="/premium/discover" className="flex min-w-0 flex-col gap-3 rounded-3xl border border-[#1E2E4F]/10 bg-white/70 p-3 shadow-sm sm:flex-row">
                  <label className="sr-only" htmlFor="discovery-query">Describe what you want to read</label>
                  <input
                    className="min-w-0 flex-1 rounded-full bg-transparent px-4 py-3 text-sm outline-none placeholder:text-black/40 focus:ring-2 focus:ring-[#7FA2CF]"
                    defaultValue={query}
                    id="discovery-query"
                    maxLength={300}
                    minLength={3}
                    name="q"
                    placeholder="A quiet mystery in a small coastal town..."
                    required
                    type="search"
                  />
                  <button className={primaryPill} type="submit">Search books</button>
                </form>
                {searchError ? <p role="status" className="livrusp-local-surface rounded-2xl border border-[#1E2E4F]/10 bg-white/65 p-5 text-sm text-black/60">Search is temporarily unavailable. Please try again shortly.</p> : null}
                {query && searchResults ? <ResultList results={searchResults} title={`Books related to “${query}”`} /> : null}
              </section>

              <section className="livrusp-unframed space-y-5">
                <div className="livrusp-theme-heading w-fit max-w-full">
                  <p className="font-mono text-[11px] uppercase tracking-wider text-[#556B45]">Explore a shelf</p>
                  <h2 className="mt-2 font-serif text-3xl text-black sm:text-4xl">Ready-made reading moods.</h2>
                </div>
                <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                  {themes.map((theme) => (
                    <Link
                      aria-current={selectedTheme === theme.slug ? "true" : undefined}
                      className={`livrusp-theme-tile rounded-2xl border p-5 transition hover:-translate-y-0.5 hover:shadow-md ${selectedTheme === theme.slug ? "border-[#1E2E4F] bg-[#D9E1F1]" : "border-[#1E2E4F]/10 bg-white/65"}`}
                      href={`/premium/discover?theme=${encodeURIComponent(theme.slug)}`}
                      key={theme.slug}
                    >
                      <span aria-hidden="true" className="font-mono text-sm text-[#556B45]">✳</span>
                      <h3 className="mt-3 font-serif text-2xl leading-tight text-black">{theme.title}</h3>
                      <p className="mt-2 text-sm leading-relaxed text-black/60">{theme.description}</p>
                    </Link>
                  ))}
                </div>
                {selectedTheme && themeResults ? <ResultList results={themeResults} title={themes.find((item) => item.slug === selectedTheme)?.title ?? "Themed shelf"} /> : null}
                {themeError ? <p role="status" className="livrusp-local-surface p-5 text-sm text-black/60 sm:p-6">This shelf could not be loaded. Try another theme.</p> : null}
              </section>

              <section className="livrusp-unframed space-y-4">
                <div className="livrusp-theme-heading w-fit max-w-full">
                  <p className="font-mono text-[11px] uppercase tracking-wider text-[#556B45]">Personalized with your reading</p>
                  <h2 className="mt-2 font-serif text-3xl text-black sm:text-4xl">Recommended for you.</h2>
                </div>
                {recommendationMessage ? (
                  <div className="livrusp-local-surface rounded-2xl border border-[#1E2E4F]/10 bg-white/65 p-5 text-sm text-black/65">
                    <p>{recommendationMessage}</p>
                    <Link className={`${secondaryPill} mt-4`} href="/onboarding">Choose your genres</Link>
                  </div>
                ) : <ResultList results={recommendations} />}
              </section>
            </>
          )}
        </main>

        <SiteFooter links={SIGNED_NAV_LINKS} />
      </div>
    </div>
  );
}
