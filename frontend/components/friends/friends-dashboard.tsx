"use client";

import Image from "next/image";
import Link from "next/link";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { getProfileAvatar, getProfileRing } from "@/app/lib/profile-utils";
import { card, primaryCompact, secondaryCompact } from "@/app/lib/ui";

type Reader = { id: number; username: string; status: "none" | "sent" | "received" | "friends"; profile_avatar: string | null; profile_ring: string | null };
type Lists = { friends: Reader[]; received: Reader[]; sent: Reader[] };

function Avatar({ reader }: { reader: Reader }) {
  const avatar = getProfileAvatar(reader.profile_avatar);
  const ring = getProfileRing(reader.profile_ring);
  return <span className="relative grid h-12 w-12 shrink-0 place-items-center rounded-full bg-[#D9E1F1] text-lg font-bold text-[#1E2E4F]">
    {avatar ? <Image src={avatar.src} alt="" width={48} height={48} className="h-12 w-12 rounded-full object-cover" /> : reader.username.slice(0, 1).toUpperCase()}
    {ring && <Image src={ring.src} alt="" width={56} height={56} className="pointer-events-none absolute -inset-1 h-14 w-14" />}
  </span>;
}

export default function FriendsDashboard() {
  const [lists, setLists] = useState<Lists>({ friends: [], received: [], sent: [] });
  const [query, setQuery] = useState("");
  const [searched, setSearched] = useState("");
  const [results, setResults] = useState<Reader[] | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    const response = await fetch("/api/friends", { cache: "no-store" });
    if (!response.ok) throw new Error("Could not load friends. Please try again.");
    setLists(await response.json() as Lists);
  }, []);
  useEffect(() => {
    let active = true;
    fetch("/api/friends", { cache: "no-store" })
      .then((response) => {
        if (!response.ok) throw new Error("Could not load friends. Please try again.");
        return response.json() as Promise<Lists>;
      })
      .then((data) => { if (active) setLists(data); })
      .catch((err: Error) => { if (active) setError(err.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  async function search(value: string) {
    const response = await fetch(`/api/friends/search?${new URLSearchParams({ q: value })}`, { cache: "no-store" });
    if (!response.ok) throw new Error("Could not search readers. Please try again.");
    setResults(await response.json() as Reader[]);
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = query.trim();
    if (!value) { setResults(null); setSearched(""); return; }
    setBusy(true); setError("");
    try { await search(value); setSearched(value); } catch (err) { setError(err instanceof Error ? err.message : "Search failed."); } finally { setBusy(false); }
  }
  async function action(id: number, kind: "send" | "accept" | "remove") {
    setBusy(true); setError("");
    try {
      const response = await fetch(`/api/friends/${id}${kind === "accept" ? "/accept" : ""}`, { method: kind === "remove" ? "DELETE" : "POST" });
      if (!response.ok) { const body = await response.json().catch(() => null); throw new Error(typeof body?.detail === "string" ? body.detail : "Could not update friendship."); }
      await load();
      if (searched) await search(searched);
    } catch (err) { setError(err instanceof Error ? err.message : "Could not update friendship."); } finally { setBusy(false); }
  }
  function rows(readers: Reader[], empty: string) {
    if (!readers.length) return <p className="text-sm text-black/60">{empty}</p>;
    return <ul className="space-y-3">{readers.map((reader) => <li key={reader.id} className="flex min-w-0 flex-wrap items-center gap-4 rounded-2xl border border-black/10 bg-white/40 p-4 livrusp-card-inset">
      <Avatar reader={reader} /><span className="min-w-0 flex-1 break-words font-semibold text-black">{reader.username}</span>
      <div className="flex flex-wrap gap-2">
        {reader.status === "friends" && <Link href={`/friends/${reader.id}`} className={primaryCompact}>View profile</Link>}
        {reader.status === "none" && <button disabled={busy} onClick={() => action(reader.id, "send")} className={primaryCompact}>Add friend</button>}
        {reader.status === "received" && <button disabled={busy} onClick={() => action(reader.id, "accept")} className={primaryCompact}>Accept</button>}
        {reader.status !== "none" && <button disabled={busy} onClick={() => action(reader.id, "remove")} className={secondaryCompact}>{reader.status === "sent" ? "Cancel" : reader.status === "received" ? "Decline" : "Remove"}</button>}
      </div>
    </li>)}</ul>;
  }
  return <div className="livrusp-unframed space-y-6">
    {error && <p role="alert" className={`${card} p-4 text-sm font-semibold text-red-700`}>{error}</p>}
    <section className={`${card} p-5 sm:p-7`}>
      <h2 className="font-serif text-3xl text-black">Find readers</h2>
      <form onSubmit={submit} className="mt-5 flex flex-wrap gap-3">
        <label htmlFor="friend-search" className="sr-only">Search by reader name</label>
        <input id="friend-search" maxLength={100} value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search by reader name" className="min-w-[12rem] flex-1 rounded-xl border border-black/20 bg-white/80 px-4 py-3 text-sm text-black" />
        <button disabled={busy} className={primaryCompact}>Search</button>
      </form>
      {results && <div className="mt-5">{rows(results, "No readers found.")}</div>}
    </section>
    <div className="grid gap-6 md:grid-cols-2">
      <section className={`${card} p-5 sm:p-7`}><h2 className="mb-5 font-serif text-3xl text-black">Received requests</h2>{loading ? <p>Loading…</p> : rows(lists.received, "No requests received.")}</section>
      <section className={`${card} p-5 sm:p-7`}><h2 className="mb-5 font-serif text-3xl text-black">Sent requests</h2>{loading ? <p>Loading…</p> : rows(lists.sent, "No requests sent.")}</section>
    </div>
    <section className={`${card} p-5 sm:p-7`}><h2 className="mb-5 font-serif text-3xl text-black">Your friends</h2>{loading ? <p>Loading…</p> : rows(lists.friends, "You have no friends yet. Search for a reader to get started.")}</section>
  </div>;
}
