import { redirect } from "next/navigation";
import { getOptionalCurrentUser } from "@/app/lib/books";
import { SIGNED_NAV_LINKS } from "@/app/lib/navigation";
import { pageBody, pageContainer } from "@/app/lib/ui";
import FriendsDashboard from "@/components/friends/friends-dashboard";
import SiteFooter from "@/components/layout/site-footer";
import SiteHeader from "@/components/layout/site-header";

export default async function FriendsPage() {
  const user = await getOptionalCurrentUser();
  if (!user) redirect("/login");
  return <div className={pageBody}><div className={pageContainer}>
    <SiteHeader activeHref="/friends" currentUser={user} />
    <main className="space-y-8 pt-4 pb-16 sm:pt-8 sm:pb-20">
      <div className="livrusp-unframed livrusp-theme-heading">
        <p className="font-mono text-[11px] uppercase tracking-wider text-[#556B45]">Your community</p>
        <h1 className="mt-3 font-serif text-5xl text-black sm:text-6xl">Friends.</h1>
        <p className="mt-4 max-w-xl text-sm text-black/60 sm:text-base">Find readers, manage requests, and explore your friends’ books.</p>
      </div>
      <FriendsDashboard />
    </main>
    <SiteFooter links={SIGNED_NAV_LINKS} />
  </div></div>;
}
