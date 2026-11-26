import Link from "next/link";
import Image from "next/image";
import { redirect } from "next/navigation";
import type { ReactNode } from "react";

import { getForYouHomeData, getOptionalCurrentUser } from "@/app/lib/books";
import { GUEST_NAV_LINKS } from "@/app/lib/navigation";
import { pageBody, pageContainer } from "@/app/lib/ui";
import HeroBookStack from "@/components/home/hero-book-stack";
import SiteFooter from "@/components/layout/site-footer";
import SiteHeader from "@/components/layout/site-header";
import ForYouHomePage from "@/components/home/for-you-home-page";
import princeCover from "@/public/book-covers/o-pequeno-principe.jpg";
import fahrenheitCover from "@/public/book-covers/fahrenheit-451.jpg";
import testamentsCover from "@/public/book-covers/the-testaments.jpg";

type BenefitItem = {
  title: string;
  description: string;
  icon: ReactNode;
};

const BENEFITS: BenefitItem[] = [
  {
    title: "Read for free",
    description:
      "Explore published books, discover new authors, and keep your next read close at hand.",
    icon: (
      <svg
        aria-hidden="true"
        className="h-5 w-5 text-black"
        fill="none"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.8"
        viewBox="0 0 24 24"
      >
        <path d="M12 7c-2-2-5-2.5-9-2v13c4-.5 7 0 9 2m0-13c2-2 5-2.5 9-2v13c-4-.5-7 0-9 2m0-13v13" />
      </svg>
    ),
  },
  {
    title: "Connect with your friends",
    description:
      "Share reviews and find books through the readers in your community.",
    icon: (
      <svg
        aria-hidden="true"
        className="h-5 w-5 text-black"
        fill="none"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.8"
        viewBox="0 0 24 24"
      >
        <circle cx="9" cy="8" r="3" />
        <path d="M3 20v-1a6 6 0 0 1 12 0v1M16 5a3 3 0 0 1 0 6m2 3a5 5 0 0 1 3 5v1" />
      </svg>
    ),
  },
  {
    title: "Search the catalog",
    description:
      "Look for books by title, author, genre, or source, then choose what to read next.",
    icon: (
      <svg
        aria-hidden="true"
        className="h-5 w-5 text-black"
        fill="none"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.8"
        viewBox="0 0 24 24"
      >
        <circle cx="10.5" cy="10.5" r="6.5" />
        <path d="m16 16 4 4" />
      </svg>
    ),
  },
  {
    title: "Publish",
    description:
      "Share original stories with readers when publishing is available for your account.",
    icon: (
      <svg
        aria-hidden="true"
        className="h-5 w-5 text-black"
        fill="none"
        stroke="currentColor"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="1.8"
        viewBox="0 0 24 24"
      >
        <path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L8 18l-4 1 1-4Z" />
      </svg>
    ),
  },
];

const STEPS = [
  {
    number: "01",
    title: "Create your account",
    description: "Join LivrUSP and make a reading space of your own.",
  },
  {
    number: "02",
    title: "Build your shelf",
    description: "Save favorites and keep a list of books to read later.",
  },
  {
    number: "03",
    title: "Start reading",
    description: "Open a book, pick up where you left off, and share what you think.",
  },
];

export default async function Home() {
  const currentUser = await getOptionalCurrentUser();

  if (currentUser) {
    if (!currentUser.onboarding_generos_concluido) {
      redirect("/onboarding");
    }
    const forYouData = await getForYouHomeData(currentUser);
    return <ForYouHomePage currentUser={currentUser} data={forYouData} />;
  }

  return (
    <div className={pageBody}>
      <div className={pageContainer}>
        <SiteHeader />

        <main>
          {/* Hero Section */}
          <section className="pt-8 pb-16 sm:pt-12 sm:pb-24">
            <h1 className="text-center font-serif text-6xl leading-[0.95] font-normal tracking-tight text-black sm:text-8xl md:text-[7.5rem] lg:text-[9rem]">
              Read everything.
            </h1>

            <div className="mt-8 sm:mt-12">
              <HeroBookStack />
            </div>
          </section>

          {/* Benefits Section */}
          <section className="border-b border-[#1E2E4F]/15 py-14 sm:py-20">
            <p className="font-mono text-[11px] font-semibold uppercase tracking-[0.16em] text-[#556B45]">
              A place for readers
            </p>

            <h2 className="mt-6 font-serif text-4xl font-normal tracking-tight text-black sm:text-5xl md:text-6xl">
              Read. Review. Publish.
            </h2>

            <p className="mt-4 max-w-xl text-sm leading-relaxed text-black/65 sm:text-base">
              Everything you love about books, in one place.
            </p>

            <div className="mt-10 grid grid-cols-1 gap-x-8 gap-y-9 border-t border-[#1E2E4F]/15 pt-9 sm:grid-cols-2 lg:grid-cols-4">
              {BENEFITS.map((benefit) => (
                <div key={benefit.title} className="flex flex-col">
                  <div className="mb-5 grid h-11 w-11 place-items-center rounded-2xl bg-[#E6EBF5]/75 text-[#1E2E4F]">{benefit.icon}</div>
                  <h3 className="font-serif text-xl font-normal text-black">
                    {benefit.title}
                  </h3>
                  <p className="mt-3 max-w-xs text-sm leading-relaxed text-black/65">
                    {benefit.description}
                  </p>
                </div>
              ))}
            </div>
          </section>

          {/* An illustrative shelf, using the same covers as the hero. */}
          <section className="grid items-center gap-10 border-b border-[#1E2E4F]/15 py-16 sm:py-24 lg:grid-cols-[0.85fr_1.15fr] lg:gap-20">
            <div>
              <p className="font-mono text-[11px] font-semibold uppercase tracking-[0.16em] text-[#556B45]">Make it yours</p>
              <h2 className="mt-5 max-w-md font-serif text-4xl leading-tight font-normal tracking-tight text-black sm:text-5xl">
                A shelf for every story.
              </h2>
              <p className="mt-5 max-w-md text-sm leading-relaxed text-black/65 sm:text-base">
                Keep track of what you’re reading, save books for later, and come back to the stories you love.
              </p>
              <Link className="mt-7 inline-flex items-center gap-2 rounded-full border border-[#1E2E4F] px-6 py-3 text-sm font-semibold text-[#1E2E4F] transition hover:bg-[#1E2E4F] hover:text-white" href="/books">
                Explore the catalog <span aria-hidden="true">↗</span>
              </Link>
            </div>

            <div aria-label="An example of a personal bookshelf" className="overflow-hidden rounded-[28px] bg-[#1E2E4F] p-5 shadow-[0_18px_45px_rgba(30,46,79,0.15)] sm:p-8">
              <div className="flex items-end justify-between gap-4 border-b border-white/20 pb-5">
                <div>
                  <p className="font-mono text-[10px] font-semibold uppercase tracking-[0.16em] text-[#B5C9E9]">A space for your books</p>
                  <h3 className="mt-2 font-serif text-2xl font-normal text-white sm:text-3xl">Your reading shelf.</h3>
                </div>
                <span className="hidden rounded-full border border-white/20 px-3 py-1 font-mono text-[10px] text-[#D9E1F1] sm:inline-flex">A little inspiration</span>
              </div>
              <div aria-hidden="true" className="mt-6 grid grid-cols-3 items-end gap-3 sm:gap-5">
                {[princeCover, testamentsCover, fahrenheitCover].map((cover) => (
                  <div key={cover.src} className="relative aspect-[2/3] overflow-hidden rounded-md bg-[#D9E1F1] shadow-[0_8px_20px_rgba(0,0,0,0.22)]">
                    <Image alt="" className="object-cover" fill sizes="(max-width: 640px) 25vw, 180px" src={cover} />
                  </div>
                ))}
              </div>
              <div className="mt-6 flex flex-wrap gap-2 font-mono text-[10px] text-[#E6EBF5]">
                <span className="rounded-full border border-white/20 px-3 py-1.5">Currently reading</span>
                <span className="rounded-full border border-white/20 px-3 py-1.5">Saved for later</span>
                <span className="rounded-full border border-white/20 px-3 py-1.5">Favorites</span>
              </div>
            </div>
          </section>

          {/* How it works */}
          <section className="border-b border-[#1E2E4F]/15 py-16 sm:py-24">
            <p className="font-mono text-[11px] font-semibold uppercase tracking-[0.16em] text-[#556B45]">How it works</p>
            <h2 className="mt-5 max-w-3xl font-serif text-4xl leading-tight font-normal tracking-tight text-black sm:text-5xl">
              Your next chapter starts here.
            </h2>

            <div className="mt-10 grid grid-cols-1 gap-9 border-t border-[#1E2E4F]/15 pt-9 sm:grid-cols-3 sm:gap-8">
              {STEPS.map((step) => (
                <div key={step.number} className="flex flex-col">
                  <span className="font-serif text-6xl leading-none font-normal text-[#58779F] sm:text-7xl">
                    {step.number}
                  </span>
                  <h3 className="mt-5 font-serif text-xl font-normal text-black">
                    {step.title}
                  </h3>
                  <p className="mt-3 max-w-xs text-sm leading-relaxed text-black/65">
                    {step.description}
                  </p>
                </div>
              ))}
            </div>
          </section>

          {/* CTA Section */}
          <section className="livrusp-dark-panel my-16 overflow-hidden rounded-[28px] bg-[#1E2E4F] px-6 py-14 text-center sm:my-24 sm:px-12 sm:py-20">
            <div className="mx-auto max-w-2xl">
              <p className="font-mono text-[11px] font-semibold uppercase tracking-[0.16em] text-[#B5C9E9]">Your next read awaits</p>
              <h2 className="mt-5 font-serif text-4xl font-normal tracking-tight text-white sm:text-5xl md:text-6xl">
                Start your story with livrUSP.
              </h2>

              <p className="mx-auto mt-5 max-w-md text-sm leading-relaxed text-[#D9E1F1] sm:text-base">
                Find your next favorite book and make a little room for reading every day.
              </p>

              <div className="mt-9 flex justify-center">
                <Link
                  className="inline-flex items-center justify-center gap-2 rounded-full bg-[#E6EBF5] px-8 py-3.5 text-sm font-semibold text-[#1E2E4F] transition hover:bg-white"
                  href="/signup"
                >
                  <span>Create your account</span>
                  <span aria-hidden="true">↗</span>
                </Link>
              </div>
            </div>
          </section>
        </main>

        <SiteFooter className="!rounded-none !px-0 !py-8" links={GUEST_NAV_LINKS} />
      </div>
    </div>
  );
}
