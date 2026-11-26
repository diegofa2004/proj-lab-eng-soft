import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";
import Link from "next/link";
import Image from "next/image";
import { getBackendUrl, getOptionalCurrentUser, type BookSearchResult } from "@/app/lib/books";
import { SIGNED_NAV_LINKS } from "@/app/lib/navigation";
import { getProfileAvatar, getProfileRing } from "@/app/lib/profile-utils";
import { accessTokenCookieName } from "@/app/lib/session";
import { card, pageBody, pageContainer } from "@/app/lib/ui";
import BookCoverCard from "@/components/books/book-cover-card";
import SiteFooter from "@/components/layout/site-footer";
import SiteHeader from "@/components/layout/site-header";

type Profile = { id: number; username: string; biography: string; profile_avatar: string | null; profile_ring: string | null; level: string | null; level_number: number; published: BookSearchResult[]; reading: { book: BookSearchResult; completed: boolean }[] };

export default async function FriendProfilePage({ params }: { params: Promise<{ id: string }> }) {
  const currentUser = await getOptionalCurrentUser();
  if (!currentUser) redirect("/login");
  const id = Number((await params).id);
  if (!Number.isSafeInteger(id) || id <= 0) notFound();
  const token = (await cookies()).get(accessTokenCookieName)?.value;
  let response: Response;
  try { response = await fetch(`${getBackendUrl()}/v2/friends/${id}/profile`, { headers: { Authorization: `Bearer ${token}` }, cache: "no-store" }); }
  catch { throw new Error("The friends service is unavailable."); }
  if (response.status === 404 || response.status === 403) notFound();
  if (!response.ok) throw new Error("The friend profile could not be loaded.");
  const profile = await response.json() as Profile;
  const avatar = getProfileAvatar(profile.profile_avatar);
  const ring = getProfileRing(profile.profile_ring);
  return <div className={pageBody}><div className={pageContainer}>
    <SiteHeader activeHref="/friends" currentUser={currentUser} />
    <main className="space-y-8 pt-4 pb-16 sm:pt-8 sm:pb-20">
      <div className="livrusp-unframed livrusp-theme-heading">
        <Link href="/friends" className="livrusp-theme-link text-sm font-semibold text-[#1E2E4F] underline">← Back to friends</Link>
        <h1 className="mt-4 font-serif text-5xl text-black sm:text-6xl">{profile.username}’s library.</h1>
        <p className="mt-4 text-sm text-black/60">Discover what your friend is reading and publishing.</p>
      </div>
      <section className={`${card} flex flex-wrap items-center gap-6 p-6 sm:p-8`}>
        <div className="relative grid h-20 w-20 shrink-0 place-items-center rounded-full bg-[#D9E1F1] text-2xl font-bold text-[#1E2E4F]">
          {avatar ? <Image src={avatar.src} alt="" width={80} height={80} className="h-full w-full rounded-full object-cover" /> : profile.username.slice(0, 1).toUpperCase()}
          {ring && <Image src={ring.src} alt="" width={96} height={96} className="pointer-events-none absolute -inset-2 h-24 w-24" />}
        </div>
        <div className="min-w-0"><h2 className="break-words font-serif text-3xl text-black">{profile.username}</h2><p className="mt-2 text-sm font-semibold text-black/70">Level {profile.level_number}{profile.level ? ` · ${profile.level}` : ""}</p><p className="mt-3 max-w-2xl whitespace-pre-wrap break-words text-sm text-black/65">{profile.biography || "No biography yet."}</p></div>
      </section>
      <section className="livrusp-unframed py-5">
        <div className="livrusp-theme-heading w-fit max-w-full"><h2 className="font-serif text-4xl text-black">Reading and read</h2></div>
        {profile.reading.length ? <div className="mt-8 flex flex-wrap gap-6 sm:gap-8">{profile.reading.map(({ book, completed }) => <BookCoverCard key={book.id_livro} book={book} badgeText={completed ? "Read" : "Reading"} />)}</div> : <p className={`${card} mt-6 w-fit p-5 text-sm text-black/65`}>No reading activity yet.</p>}
      </section>
      <section className="livrusp-unframed py-5">
        <div className="livrusp-theme-heading w-fit max-w-full"><h2 className="font-serif text-4xl text-black">Published books</h2></div>
        {profile.published.length ? <div className="mt-8 flex flex-wrap gap-6 sm:gap-8">{profile.published.map((book) => <BookCoverCard key={book.id_livro} book={book} />)}</div> : <p className={`${card} mt-6 w-fit p-5 text-sm text-black/65`}>No published books yet.</p>}
      </section>
    </main>
    <SiteFooter links={SIGNED_NAV_LINKS} />
  </div></div>;
}
