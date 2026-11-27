import type { Metadata } from "next";
import Link from "next/link";

import { getGenres } from "@/app/lib/books";
import { SIGNED_NAV_LINKS } from "@/app/lib/navigation";
import { requireUserProfile } from "@/app/lib/profile";
import { getOwnedBook } from "@/app/lib/writing";
import { card, pageBody, pageContainer, primaryCompact, secondaryCompact } from "@/app/lib/ui";
import SiteFooter from "@/components/layout/site-footer";
import SiteHeader from "@/components/layout/site-header";
import PublicationForm from "@/components/publishing/publication-form";

export const metadata: Metadata = {
  title: "Publish a book · LivrUSP",
};

export default async function PublishPage({
  searchParams,
}: {
  searchParams: Promise<{ book?: string | string[] }>;
}) {
  const params = await searchParams;
  const [profile, genres] = await Promise.all([
    requireUserProfile(),
    getGenres(true),
  ]);
  const canPublish = Boolean(profile.is_admin || profile.pode_publicar || profile.is_premium);
  const today = new Date().toISOString().slice(0, 10);
  const rawBookId = params.book;
  const bookId = typeof rawBookId === "string" && /^\d+$/.test(rawBookId) ? Number(rawBookId) : 0;
  const draftRequested = rawBookId !== undefined;
  const draftResult = canPublish && Number.isSafeInteger(bookId) && bookId > 0
    ? await getOwnedBook(bookId)
    : null;
  const draft = draftResult?.status === "ok" &&
    draftResult.book.id_publicador === profile.id_usuario &&
    (draftResult.book.status_publicacao === "rascunho" ||
      (draftResult.book.status_publicacao === "arquivado" && !draftResult.book.edicao_antiga)) &&
    draftResult.book.total_capitulos > 0
      ? draftResult.book
      : null;

  return (
    <div className={pageBody}>
      <div className={pageContainer}>
        <SiteHeader
          activeHref="/publish"
          currentUser={{
            username: profile.nome_perfil,
            is_admin: Boolean(profile.is_admin),
            id_avatar: profile.id_avatar,
            id_icone: profile.id_icone,
            profile_ring: profile.profile_ring,
            profile_avatar: profile.profile_avatar,
            nivel: profile.nivel,
          }}
        />

        <main className="space-y-8 pt-4 pb-16 sm:pt-8 sm:pb-20">
          <div className="livrusp-unframed livrusp-theme-heading">
            <p className="font-mono text-[11px] uppercase tracking-wider text-[#556B45]">
              Publishing
            </p>
            <h1 className="mt-3 font-serif text-5xl leading-[0.98] font-normal tracking-tight text-black sm:text-6xl md:text-7xl">
              Bring a story to the catalog.
            </h1>
            <p className="mt-4 max-w-2xl text-sm leading-relaxed text-black/60 sm:text-base">
              Publish an EPUB3 book for the LivrUSP community. You can save a draft, upload a file,
              and make it available when the metadata is ready.
            </p>
          </div>

          {canPublish && draftRequested && !draft ? (
            <section className={`p-6 sm:p-8 ${card}`} role="alert">
              <h2 className="font-serif text-3xl text-black">Draft unavailable.</h2>
              <p className="mt-3 text-sm text-black/65">
                {draftResult?.status === "unavailable"
                  ? draftResult.detail
                  : "Choose one of your unpublished stories with at least one chapter."}
              </p>
              <Link className={`${secondaryCompact} mt-5`} href="/write">Back to writing</Link>
            </section>
          ) : canPublish ? (
            <PublicationForm
              authorName={profile.nome_perfil}
              genres={genres}
              initialBook={draft ? {
                id_livro: draft.id_livro,
                titulo: draft.titulo,
                descricao: draft.descricao,
                data_publicacao: draft.data_publicacao,
                total_paginas: draft.total_paginas,
                generos_canonicos: draft.generos_canonicos,
                total_capitulos: draft.total_capitulos,
                tem_capa: draft.tem_capa,
              } : null}
              key={draft?.id_livro ?? "new"}
              today={today}
            />
          ) : (
            <section className={`p-6 sm:p-8 lg:p-10 ${card}`}>
              <p className="font-mono text-[11px] font-semibold uppercase tracking-[0.16em] text-[#556B45]">
                Publishing access
              </p>
              <h2 className="mt-3 font-serif text-4xl leading-[0.98] tracking-tight text-black sm:text-5xl">
                This shelf is still locked.
              </h2>
              <p className="mt-4 max-w-2xl text-sm leading-relaxed text-black/65 sm:text-base">
                Premium subscribers can publish immediately. Free readers can publish after reaching
                level 4 and recording at least five hours of active reading.
              </p>
              <div className="mt-7 flex flex-wrap gap-3">
                <Link className={primaryCompact} href="/subscription">
                  See subscription plans
                </Link>
                <Link className={secondaryCompact} href="/profile">
                  View your profile
                </Link>
              </div>
            </section>
          )}
        </main>

        <SiteFooter links={SIGNED_NAV_LINKS} />
      </div>
    </div>
  );
}
