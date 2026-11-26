"use client";

import Image from "next/image";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type SyntheticEvent, useMemo, useState } from "react";

import {
  formatProfileLevel,
  getAssetLockState,
  getProfileAvatar,
  getProfileBackground,
  getProfileRing,
  MAX_BIOGRAPHY_LENGTH,
  PROFILE_BACKGROUNDS,
  PROFILE_AVATARS,
  PROFILE_RINGS,
  resolveAssetImageUrl,
  type PointMovement,
  type ProfileAsset,
  type ProfileAvatarId,
  type ProfileBackgroundId,
  type ProfileDashboardStats,
  type ProfileLevel,
  type ProfileRingId,
  type UserProfile,
} from "@/app/lib/profile-utils";
import { card, cardInset, cardInsetMuted } from "@/app/lib/ui";
import LogoutButton from "@/components/auth/logout-button";

type FormStatus = "idle" | "submitting" | "success" | "error";

type ProfileEditorProps = {
  initialProfile: UserProfile;
  assets: ProfileAsset[];
  levels: ProfileLevel[];
  stats: ProfileDashboardStats;
  pointMovements: PointMovement[];
  pointMovementsError: string | null;
};

const labelClassName =
  "block font-mono text-[11px] font-semibold uppercase tracking-wider text-[#556B45]";
const fieldClassName =
  "mt-1.5 block w-full rounded-xl border border-black/15 bg-white px-3.5 py-2.5 text-sm text-black shadow-2xs outline-none transition placeholder:text-black/40 hover:border-[#1E2E4F]/50 focus:border-[#1E2E4F] focus:ring-2 focus:ring-[#82A7D5]/50";

const LEVEL_THRESHOLDS = [0, 6, 12, 24, 36, 48, 66, 84];

function AssetLock({ level, premium = false, publication = false }: { level: number; premium?: boolean; publication?: boolean }) {
  return (
    <span aria-label={publication ? "Publish a book to unlock" : premium ? "Requires Premium" : `Locked until level ${level}`} className="absolute inset-0 z-10 grid place-items-center bg-black/55 text-white">
      <svg aria-hidden="true" className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="2">
        <rect x="5" y="10" width="14" height="10" rx="2" />
        <path strokeLinecap="round" d="M8 10V7a4 4 0 1 1 8 0v3m-4 4v2" />
      </svg>
    </span>
  );
}

function getInitials(name: string): string {
  const cleaned = name.trim();
  if (!cleaned) {
    return "LU";
  }

  const parts = cleaned.split(/[\s._-]+/).filter(Boolean);
  if (parts.length >= 2) {
    return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  }
  return cleaned.slice(0, 2).toUpperCase();
}

function formatReadingTime(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds <= 0) {
    return "0m";
  }
  const totalMinutes = Math.max(1, Math.round(seconds / 60));
  if (totalMinutes < 60) {
    return `${totalMinutes}m`;
  }
  const hours = Math.floor(totalMinutes / 60);
  const mins = totalMinutes % 60;
  return mins > 0 ? `${hours}h ${mins}m` : `${hours}h`;
}


function formatPointDate(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }

  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  }).format(parsed);
}

function pointMovementLabel(movement: PointMovement): string {
  if (movement.motivo === "inatividade") return "Inactivity deduction";
  if (movement.motivo === "tempo_leitura") return "Reading time";
  if (movement.motivo === "leitura") return "Book completed";
  if (movement.chave_evento.startsWith("progression:floor:")) return "Balance protection adjustment";
  if (movement.chave_evento.startsWith("demo-progression:")) return "Demo progression adjustment";
  return "Point adjustment";
}

function formatPoints(points: number): string {
  return `${points > 0 ? "+" : ""}${points} pts`;
}

function AssetGraphic({
  asset,
  fallbackText,
  sizeClassName = "h-14 w-14",
  shapeClassName = "rounded-2xl",
}: {
  asset: ProfileAsset | null;
  fallbackText: string;
  sizeClassName?: string;
  shapeClassName?: string;
}) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const resolvedUrl = asset ? resolveAssetImageUrl(asset.arquivo) : "";
  const showImage = Boolean(asset && resolvedUrl && failedSrc !== resolvedUrl);

  if (showImage && asset) {
    return (
      <div
        className={`relative overflow-hidden border border-black/10 bg-[#1E2E4F]/10 ${shapeClassName} ${sizeClassName}`}
      >
        <Image
          alt={asset.nome}
          className="h-full w-full object-cover"
          height={96}
          onError={() => setFailedSrc(resolvedUrl)}
          src={resolvedUrl}
          unoptimized
          width={96}
        />
      </div>
    );
  }

  return (
    <div
      aria-hidden="true"
      className={`flex items-center justify-center border border-black/15 bg-[#1E2E4F] font-serif text-xl font-normal tracking-tight text-[#F7F3E8] shadow-xs ${shapeClassName} ${sizeClassName}`}
    >
      {fallbackText}
    </div>
  );
}

export default function ProfileEditor({
  initialProfile,
  assets,
  levels,
  stats,
  pointMovements,
  pointMovementsError,
}: ProfileEditorProps) {
  const router = useRouter();
  const [savedProfile, setSavedProfile] = useState<UserProfile>(initialProfile);
  const [biografia, setBiografia] = useState<string>(initialProfile.biografia ?? "");
  const [selectedAvatarId, setSelectedAvatarId] = useState<number | null>(
    initialProfile.id_avatar ?? null,
  );
  const [selectedIconId, setSelectedIconId] = useState<number | null>(
    initialProfile.id_icone ?? null,
  );
  const [selectedRingId, setSelectedRingId] = useState<ProfileRingId | null>(
    initialProfile.profile_ring ?? null,
  );
  const [selectedBackgroundId, setSelectedBackgroundId] = useState<ProfileBackgroundId | null>(
    initialProfile.profile_background ?? null,
  );
  const [selectedProfileAvatarId, setSelectedProfileAvatarId] = useState<ProfileAvatarId | null>(
    initialProfile.profile_avatar ?? null,
  );
  const [formStatus, setFormStatus] = useState<FormStatus>("idle");
  const [message, setMessage] = useState<string>("");
  const [demoPending, setDemoPending] = useState(false);
  const [demoMessage, setDemoMessage] = useState("");

  const avatarAssets = useMemo(
    () => assets.filter((asset) => asset.tipo === "avatar"),
    [assets],
  );
  const iconAssets = useMemo(
    () => assets.filter((asset) => asset.tipo === "icone"),
    [assets],
  );

  const selectedAvatarAsset = useMemo(
    () => avatarAssets.find((item) => item.id_asset === selectedAvatarId) ?? null,
    [avatarAssets, selectedAvatarId],
  );
  const selectedIconAsset = useMemo(
    () => iconAssets.find((item) => item.id_asset === selectedIconId) ?? null,
    [iconAssets, selectedIconId],
  );
  const selectedRing = getProfileRing(selectedRingId);
  const selectedBackground = getProfileBackground(selectedBackgroundId);
  const selectedIllustratedAvatar = getProfileAvatar(selectedProfileAvatarId);

  function illustratedAssetState(category: "avatars" | "rings" | "backgrounds", id: string) {
    const publication = category === "rings" && id === "publisher";
    const requiredPoints = savedProfile.asset_requirements?.[category]?.[id];
    const requiredLevel = requiredPoints === undefined ? null : LEVEL_THRESHOLDS.indexOf(requiredPoints) + 1;
    const premium = savedProfile.premium_assets?.[category]?.includes(id) ?? false;
    return {
      requiredLevel,
      premium,
      publication,
      locked: publication ? !savedProfile.has_published_book : (premium && !savedProfile.is_premium) || (!savedProfile.is_admin && (requiredPoints === undefined || savedProfile.pontos_leitura < requiredPoints)),
    };
  }

  function sortIllustratedAssets<T extends { id: string }>(
    assets: readonly T[],
    category: "avatars" | "rings" | "backgrounds",
  ): T[] {
    const premiumAssets = savedProfile.premium_assets?.[category] ?? [];
    const requirements = savedProfile.asset_requirements?.[category] ?? {};
    return [...assets].sort((a, b) => {
      const premiumOrder = Number(premiumAssets.includes(a.id)) - Number(premiumAssets.includes(b.id));
      if (premiumOrder !== 0) return premiumOrder;
      if (category === "rings" && (a.id === "publisher" || b.id === "publisher")) {
        return Number(a.id === "publisher") - Number(b.id === "publisher");
      }
      return (requirements[a.id] ?? Number.MAX_SAFE_INTEGER) -
        (requirements[b.id] ?? Number.MAX_SAFE_INTEGER);
    });
  }

  const nextLevel = useMemo(() => {
    const sorted = levels.filter((level) => LEVEL_THRESHOLDS.includes(level.pontos_minimos))
      .sort((a, b) => a.pontos_minimos - b.pontos_minimos);
    return (
      sorted.find((level) => level.pontos_minimos > savedProfile.pontos_leitura) ?? null
    );
  }, [levels, savedProfile.pontos_leitura]);

  const recentPointMovements = pointMovements.filter((movement) => movement.quantidade !== 0).slice(0, 3);

  const hasChanges =
    biografia !== (savedProfile.biografia ?? "") ||
    selectedAvatarId !== (savedProfile.id_avatar ?? null) ||
    selectedIconId !== (savedProfile.id_icone ?? null) ||
    selectedRingId !== (savedProfile.profile_ring ?? null) ||
    selectedBackgroundId !== (savedProfile.profile_background ?? null) ||
    selectedProfileAvatarId !== (savedProfile.profile_avatar ?? null);

  const isSubmitting = formStatus === "submitting";
  const remainingChars = MAX_BIOGRAPHY_LENGTH - biografia.length;
  const userInitials = getInitials(savedProfile.nome_perfil);

  async function adjustProgression(action: "add_point" | "remove_point" | "level_up" | "level_down") {
    setDemoPending(true);
    setDemoMessage("");
    try {
      const response = await fetch("/api/profile/progression", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action }),
      });
      const data = (await response.json()) as UserProfile & { detail?: string };
      if (!response.ok) throw new Error(data.detail || "Could not update progression.");
      setSavedProfile(data);
      setDemoMessage("Progression updated.");
      router.refresh();
    } catch (error) {
      setDemoMessage(error instanceof Error ? error.message : "Could not update progression.");
    } finally {
      setDemoPending(false);
    }
  }

  function handleReset() {
    setBiografia(savedProfile.biografia ?? "");
    setSelectedAvatarId(savedProfile.id_avatar ?? null);
    setSelectedIconId(savedProfile.id_icone ?? null);
    setSelectedRingId(savedProfile.profile_ring ?? null);
    setSelectedBackgroundId(savedProfile.profile_background ?? null);
    setSelectedProfileAvatarId(savedProfile.profile_avatar ?? null);
    setFormStatus("idle");
    setMessage("");
  }

  async function handleSubmit(event: SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();

    if (biografia.length > MAX_BIOGRAPHY_LENGTH) {
      setFormStatus("error");
      setMessage(`Biography must be at most ${MAX_BIOGRAPHY_LENGTH} characters long.`);
      return;
    }

    setFormStatus("submitting");
    setMessage("");

    try {
      const response = await fetch("/api/profile", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          biografia,
          id_avatar: selectedAvatarId,
          id_icone: selectedIconId,
          ...(selectedRingId !== savedProfile.profile_ring && { profile_ring: selectedRingId }),
          ...(selectedBackgroundId !== savedProfile.profile_background && { profile_background: selectedBackgroundId }),
          ...(selectedProfileAvatarId !== savedProfile.profile_avatar && { profile_avatar: selectedProfileAvatarId }),
        }),
      });

      const data = (await response.json().catch(() => null)) as
        | (UserProfile & { detail?: unknown })
        | { detail?: unknown }
        | null;

      if (!response.ok) {
        const errorDetail =
          data && typeof data.detail === "string"
            ? data.detail
            : "Could not save your profile changes. Please try again.";
        setFormStatus("error");
        setMessage(errorDetail);
        return;
      }

      if (data && "id_usuario" in data) {
        setSavedProfile(data);
        setBiografia(data.biografia ?? "");
        setSelectedAvatarId(data.id_avatar ?? null);
        setSelectedIconId(data.id_icone ?? null);
        setSelectedRingId(data.profile_ring ?? null);
        setSelectedBackgroundId(data.profile_background ?? null);
        setSelectedProfileAvatarId(data.profile_avatar ?? null);
      } else {
        setSavedProfile((prev) => ({
          ...prev,
          biografia,
          id_avatar: selectedAvatarId,
          id_icone: selectedIconId,
          profile_ring: selectedRingId,
          profile_background: selectedBackgroundId,
          profile_avatar: selectedProfileAvatarId,
        }));
      }

      setFormStatus("success");
      setMessage("Your profile has been updated.");
      router.refresh();
    } catch {
      setFormStatus("error");
      setMessage("Unable to reach the profile service. Please try again.");
    }
  }

  return (
    <div className="grid gap-8 lg:grid-cols-12 lg:items-start">
      {/* Left Column: Live Reader Card & Account Overview */}
      <aside aria-label="Reader profile preview" className="space-y-6 lg:col-span-5">
        <section className={`${card} p-6 sm:p-8`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#556B45]">
              Reader Card Preview
            </span>
            {hasChanges ? (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-700/25 bg-amber-100/80 px-3 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-amber-900">
                <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-amber-600" />
                Unsaved preview
              </span>
            ) : (
              <span className="inline-flex items-center rounded-full border border-[#556B45]/25 bg-white/70 px-3 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-[#556B45]">
                Synced
              </span>
            )}
          </div>

          {/* Avatar + Identity */}
          <div className="mt-6 flex items-start gap-5">
            <div className="relative shrink-0">
              {selectedIllustratedAvatar ? (
                <div className="h-20 w-20 overflow-hidden rounded-full border border-black/10 bg-[#1E2E4F]/10 sm:h-24 sm:w-24">
                  <Image
                    alt=""
                    className="h-full w-full object-cover"
                    height={176}
                    src={selectedIllustratedAvatar.src}
                    unoptimized
                    width={176}
                  />
                </div>
              ) : (
                <AssetGraphic
                  asset={selectedAvatarAsset}
                  fallbackText={userInitials}
                  shapeClassName="rounded-full"
                  sizeClassName="h-20 w-20 sm:h-24 sm:w-24 text-2xl sm:text-3xl"
                />
              )}
              {selectedRing ? (
                <span
                  aria-hidden="true"
                  className="pointer-events-none absolute -inset-2 z-10 block h-[calc(100%+16px)] w-[calc(100%+16px)] overflow-hidden rounded-full"
                >
                  <Image
                    alt=""
                    className="h-full w-full scale-[1.08]"
                    height={112}
                    src={selectedRing.src}
                    unoptimized
                    width={112}
                  />
                </span>
              ) : null}
              {selectedIconAsset ? (
                <div
                  className=" -bottom-2 -right-2 absolute z-20 flex h-9 w-9 items-center justify-center overflow-hidden rounded-full border-2 border-[#E6EBF5] bg-white shadow-sm"
                  title={`Icon: ${selectedIconAsset.nome}`}
                >
                  <AssetGraphic
                    asset={selectedIconAsset}
                    fallbackText="★"
                    sizeClassName="h-full w-full rounded-full border-0 text-xs"
                  />
                </div>
              ) : null}
            </div>

            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="truncate font-serif text-3xl leading-tight font-normal tracking-tight text-black sm:text-4xl">
                  {savedProfile.nome_perfil}
                </h2>
              </div>
              <p className="mt-1 truncate font-mono text-xs text-black/60">
                {savedProfile.email}
              </p>

              <div className="mt-3 flex flex-wrap gap-1.5">
                <span className="inline-flex items-center rounded-full border border-[#1E2E4F]/20 bg-[#D9E1F1] px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-[#1E2E4F]">
                  Level · {formatProfileLevel(savedProfile.nivel)}
                </span>
                {savedProfile.is_premium ? (
                  <span className="inline-flex items-center rounded-full border border-amber-500/30 bg-amber-100/90 px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-amber-900">
                    ★ Premium
                  </span>
                ) : (
                  <span className="inline-flex items-center rounded-full border border-black/10 bg-white/80 px-2.5 py-0.5 font-mono text-[10px] font-medium uppercase tracking-wider text-black/65">
                    Standard Plan
                  </span>
                )}
                {savedProfile.pode_publicar ? (
                  <span className="inline-flex items-center rounded-full border border-[#556B45]/30 bg-[#556B45]/15 px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-[#3A4B2E]">
                    Publisher
                  </span>
                ) : null}
                {savedProfile.is_admin ? (
                  <span className="inline-flex items-center rounded-full border border-[#1E2E4F] bg-[#1E2E4F] px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-white">
                    Admin
                  </span>
                ) : null}
              </div>

              <div className="mt-2.5">
                <Link
                  className="inline-flex items-center font-mono text-[11px] font-semibold text-[#1E2E4F] transition hover:underline"
                  href="/subscription"
                >
                  {savedProfile.is_premium ? "Manage subscription →" : "Upgrade to Premium →"}
                </Link>
              </div>
            </div>
          </div>

          {/* Equipped cosmetics summary */}
          <div className={`mt-6 grid grid-cols-2 gap-3 p-3.5 text-xs ${cardInset}`}>
            <div className="min-w-0">
              <span className="font-mono text-[10px] uppercase tracking-wider text-[#556B45]">
                Avatar
              </span>
              <p className="mt-0.5 break-words font-semibold text-[#1E2E4F] [overflow-wrap:anywhere]">
                {selectedIllustratedAvatar
                  ? selectedIllustratedAvatar.label
                  : selectedAvatarAsset
                    ? selectedAvatarAsset.nome
                    : "Default monogram"}
              </p>
            </div>
            <div className="min-w-0">
              <span className="font-mono text-[10px] uppercase tracking-wider text-[#556B45]">
                Badge Icon
              </span>
              <p className="mt-0.5 break-words font-semibold text-[#1E2E4F] [overflow-wrap:anywhere]">
                {selectedIconAsset ? selectedIconAsset.nome : "No icon equipped"}
              </p>
            </div>
            <div className="min-w-0">
              <span className="font-mono text-[10px] uppercase tracking-wider text-[#556B45]">
                Profile Ring
              </span>
              <p className="mt-0.5 break-words font-semibold text-[#1E2E4F] [overflow-wrap:anywhere]">
                {selectedRing ? selectedRing.label : "No ring equipped"}
              </p>
            </div>
            <div className="min-w-0">
              <span className="font-mono text-[10px] uppercase tracking-wider text-[#556B45]">
                Background
              </span>
              <p className="mt-0.5 break-words font-semibold text-[#1E2E4F] [overflow-wrap:anywhere]">
                {selectedBackground ? selectedBackground.label : "Default background"}
              </p>
            </div>
          </div>

          {/* Live Biography Preview */}
          <div className="mt-6 border-t border-black/10 pt-5">
            <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#556B45]">
              Biography
            </span>
            {biografia.trim().length > 0 ? (
              <p className="mt-2 whitespace-pre-line break-words text-sm leading-relaxed text-black/80">
                {biografia}
              </p>
            ) : (
              <p className="mt-2 italic text-sm leading-relaxed text-black/45">
                No biography written yet. Share your favorite books, genres, or reading goals in the editor.
              </p>
            )}
          </div>

          {/* Reading Progress & Points Summary */}
          <dl className="mt-6 grid grid-cols-3 gap-3 border-t border-black/10 pt-5 text-center">
            <div className={`px-3 py-3 ${cardInset}`}>
              <dt className="font-mono text-[10px] uppercase tracking-wider text-[#556B45]">
                Points
              </dt>
              <dd className="mt-1 font-serif text-2xl leading-none text-black">
                {savedProfile.pontos_leitura}
              </dd>
            </div>
            <div className={`px-3 py-3 ${cardInset}`}>
              <dt className="font-mono text-[10px] uppercase tracking-wider text-[#556B45]">
                Books Read
              </dt>
              <dd className="mt-1 font-serif text-2xl leading-none text-black">
                {stats.booksCompleted}
              </dd>
            </div>
            <div className={`px-3 py-3 ${cardInset}`}>
              <dt className="font-mono text-[10px] uppercase tracking-wider text-[#556B45]">
                Pages
              </dt>
              <dd className="mt-1 font-serif text-2xl leading-none text-black">
                {stats.pagesRead}
              </dd>
            </div>
          </dl>

          {nextLevel ? (
            <div className={`mt-4 px-4 py-3 text-xs text-black/75 ${cardInsetMuted}`}>
              <div className="flex items-center justify-between gap-2 font-mono text-[11px]">
                <span className="font-semibold text-[#1E2E4F]">
                  Next level: {formatProfileLevel(nextLevel.nome)}
                </span>
                <span className="text-[#556B45]">
                  {Math.max(0, savedProfile.pontos_leitura)} / {nextLevel.pontos_minimos} pts
                </span>
              </div>
              <div
                aria-hidden="true"
                className="mt-2 h-2 w-full overflow-hidden rounded-full bg-white/80"
              >
                <div
                  className="h-full rounded-full bg-[#1E2E4F] transition-all"
                  style={{
                    width: `${Math.min(
                      100,
                      Math.max(
                        0,
                        Math.round(
                          (Math.max(0, savedProfile.pontos_leitura) /
                            Math.max(1, nextLevel.pontos_minimos)) *
                            100,
                        ),
                      ),
                    )}%`,
                  }}
                />
              </div>
              <p className="mt-1.5 text-[11px] text-black/60">
                Earn {Math.max(0, nextLevel.pontos_minimos - savedProfile.pontos_leitura)} more{" "}
                {nextLevel.pontos_minimos - savedProfile.pontos_leitura === 1
                  ? "point"
                  : "points"}{" "}
                through reading to unlock {formatProfileLevel(nextLevel.nome)}. Earn one point
                for every 10 minutes of active reading.
              </p>
            </div>
          ) : null}

          {!savedProfile.is_premium && !savedProfile.is_admin && !savedProfile.pode_publicar ? (
            <div className={`mt-4 px-4 py-3 text-xs text-black/75 ${cardInsetMuted}`}>
              <p className="font-semibold text-[#1E2E4F]">Publishing access</p>
              <p className="mt-1">
                Reach level 4 and read for 5 active hours, or subscribe to Premium for immediate access.
              </p>
              <p className="mt-1 text-black/60">
                Level {savedProfile.numero_nivel} / 4 · {Math.min(5, savedProfile.tempo_leitura_segundos / 3600).toFixed(1)} / 5 hours
              </p>
            </div>
          ) : null}


          <div className={`mt-6 p-4 ${cardInset}`}>
            <p className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#556B45]">
              Points history
            </p>

            {pointMovementsError ? (
              <p className="mt-3 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800" role="alert">
                {pointMovementsError}
              </p>
            ) : recentPointMovements.length > 0 ? (
                <ul className="mt-3">
                {recentPointMovements.map((movement) => (
                  <li
                    className="flex items-center justify-between gap-3 border-t border-black/10 py-2 first:border-t-0 first:pt-0 last:pb-0"
                    key={movement.id_movimento}
                  >
                    <div>
                      <p className="text-xs font-semibold text-[#1E2E4F]">{pointMovementLabel(movement)}</p>
                      <p className="text-[11px] text-black/55">
                        {formatPointDate(movement.data_referencia ?? movement.data_hora)}
                      </p>
                    </div>
                    <span className="font-mono text-xs font-semibold text-[#1E2E4F]">
                      {formatPoints(movement.quantidade)}
                    </span>
                  </li>
                ))}
                </ul>
            ) : (
              <p className="mt-3 rounded-xl bg-white/70 px-3 py-2 text-xs text-black/60">
                No points recorded yet. Read to start earning points.
              </p>
            )}

          </div>

          <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-black/10 pt-5">
            <Link
              className="text-xs font-semibold text-[#1E2E4F] transition hover:underline sm:text-sm"
              href="/home"
            >
              ← Back to my shelves
            </Link>
            <LogoutButton />
          </div>
        </section>

        <section aria-labelledby="demo-progression-heading" className={`${card} p-6 sm:p-8`}>
          <p className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#556B45]">
            Demo controls
          </p>
          <h2 className="mt-2 font-serif text-2xl text-black" id="demo-progression-heading">
            Try levels and points
          </h2>
          <p className="mt-2 text-xs leading-relaxed text-black/60">
            Adjust your own points or jump between levels. Reading time is unchanged.
          </p>
          <div className="mt-4 grid grid-cols-2 gap-2">
            <button className="rounded-full border border-black/15 bg-white/75 px-3 py-2 text-sm font-semibold text-[#1E2E4F] disabled:cursor-not-allowed disabled:opacity-45" disabled={demoPending || savedProfile.pontos_leitura <= 0} onClick={() => void adjustProgression("remove_point")} type="button">− Point</button>
            <button className="rounded-full border border-black/15 bg-white/75 px-3 py-2 text-sm font-semibold text-[#1E2E4F] disabled:cursor-not-allowed disabled:opacity-45" disabled={demoPending} onClick={() => void adjustProgression("add_point")} type="button">+ Point</button>
            <button className="rounded-full border border-black/15 bg-white/75 px-3 py-2 text-sm font-semibold text-[#1E2E4F] disabled:cursor-not-allowed disabled:opacity-45" disabled={demoPending || savedProfile.numero_nivel <= 1} onClick={() => void adjustProgression("level_down")} type="button">− Level</button>
            <button className="rounded-full border border-black/15 bg-white/75 px-3 py-2 text-sm font-semibold text-[#1E2E4F] disabled:cursor-not-allowed disabled:opacity-45" disabled={demoPending || savedProfile.numero_nivel >= 8} onClick={() => void adjustProgression("level_up")} type="button">+ Level</button>
          </div>
          {demoMessage ? <p className="mt-3 text-xs text-black/70" role="status">{demoMessage}</p> : null}
        </section>
      </aside>

      {/* Right Column: Profile Editor Form */}
      <section
        aria-labelledby="profile-editor-heading"
        className={`${card} p-6 sm:p-8 lg:col-span-7`}
      >
        <div className="border-b border-black/10 pb-5">
          <p className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[#556B45]">
            Profile Editor
          </p>
          <h2
            className="mt-2 font-serif text-3xl font-normal tracking-tight text-black sm:text-4xl"
            id="profile-editor-heading"
          >
            Edit your reader profile
          </h2>
          <p className="mt-2 text-sm leading-relaxed text-black/65">
            Update your public biography and choose how your profile appears across reviews and community shelves.
          </p>
        </div>

        <form className="mt-6 space-y-8" noValidate onSubmit={handleSubmit}>
          {/* Read-only Account Credentials */}
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className={labelClassName} htmlFor="profile-username">
                Username
              </label>
              <input
                className={`${fieldClassName} cursor-not-allowed bg-white/60 text-black/70`}
                disabled
                id="profile-username"
                readOnly
                type="text"
                value={savedProfile.nome_perfil}
              />
              <p className="mt-1 font-mono text-[11px] text-black/50">
                Unique public handle (#{savedProfile.id_usuario})
              </p>
            </div>

            <div>
              <label className={labelClassName} htmlFor="profile-email">
                Email address
              </label>
              <input
                className={`${fieldClassName} cursor-not-allowed bg-white/60 text-black/70`}
                disabled
                id="profile-email"
                readOnly
                type="email"
                value={savedProfile.email}
              />
              <p className="mt-1 font-mono text-[11px] text-black/50">
                Private · never shown on public profiles
              </p>
            </div>
          </div>

          {/* Biography Input */}
          <div>
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <label className={labelClassName} htmlFor="profile-biography">
                Biography
              </label>
              <span
                className={`font-mono text-[11px] ${
                  remainingChars < 200 ? "font-semibold text-amber-800" : "text-[#556B45]"
                }`}
              >
                {biografia.length} / {MAX_BIOGRAPHY_LENGTH} characters
              </span>
            </div>

            <textarea
              className={`${fieldClassName} min-h-[140px] resize-y leading-relaxed`}
              id="profile-biography"
              maxLength={MAX_BIOGRAPHY_LENGTH}
              name="biografia"
              onChange={(event) => {
                setBiografia(event.target.value);
                if (formStatus !== "idle") {
                  setFormStatus("idle");
                  setMessage("");
                }
              }}
              placeholder="Tell fellow readers about your favorite genres, authors, or what you are currently reading..."
              rows={5}
              value={biografia}
            />

            <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs text-black/60">
                Shown on your public reader profile. Leave blank if you prefer not to display a bio.
              </p>
              {biografia.length > 0 ? (
                <button
                  className="font-mono text-[11px] font-semibold text-[#1E2E4F] transition hover:underline"
                  onClick={() => {
                    setBiografia("");
                    if (formStatus !== "idle") {
                      setFormStatus("idle");
                      setMessage("");
                    }
                  }}
                  type="button"
                >
                  Clear biography
                </button>
              ) : null}
            </div>
          </div>

          {/* Platform Avatar Selector */}
          <fieldset className="border-t border-black/10 pt-6">
            <legend className={labelClassName}>Additional Profile Avatars</legend>
            <p className="mt-1 text-xs leading-relaxed text-black/60">
              Use a platform avatar or the default monogram. Choosing one here removes any illustrated avatar selection.
            </p>

            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              {/* Default Monogram Option */}
              <button
                aria-pressed={selectedAvatarId === null && selectedProfileAvatarId === null}
                className={`flex items-center gap-3.5 rounded-2xl border p-3.5 text-left transition ${
                  selectedAvatarId === null && selectedProfileAvatarId === null
                    ? "border-[#1E2E4F] bg-white ring-2 ring-[#1E2E4F]/20 shadow-xs"
                    : "border-black/15 bg-white/70 hover:border-[#1E2E4F]/50 hover:bg-white"
                }`}
                onClick={() => {
                  setSelectedAvatarId(null);
                  setSelectedProfileAvatarId(null);
                  if (formStatus !== "idle") {
                    setFormStatus("idle");
                    setMessage("");
                  }
                }}
                type="button"
              >
                <AssetGraphic
                  asset={null}
                  fallbackText={userInitials}
                  sizeClassName="h-14 w-14 shrink-0 text-lg"
                />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-serif text-lg text-black">
                      Default monogram
                    </span>
                    {selectedAvatarId === null && selectedProfileAvatarId === null ? (
                      <span className="shrink-0 rounded-full bg-[#1E2E4F] px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-white">
                        Selected
                      </span>
                    ) : null}
                  </div>
                  <p className="mt-0.5 font-mono text-[11px] text-[#556B45]">
                    Classic LivrUSP initials
                  </p>
                </div>
              </button>

              {/* Platform Avatar Assets */}
              {avatarAssets.map((asset) => {
                const lockState = getAssetLockState(asset, savedProfile, levels);
                const isSelected =
                  selectedAvatarId === asset.id_asset && selectedProfileAvatarId === null;
                const isDisabled = lockState.isLocked && !isSelected;

                return (
                  <button
                    aria-pressed={isSelected}
                    className={`flex items-center gap-3.5 rounded-2xl border p-3.5 text-left transition ${
                      isSelected
                        ? "border-[#1E2E4F] bg-white ring-2 ring-[#1E2E4F]/20 shadow-xs"
                        : isDisabled
                          ? "cursor-not-allowed border-black/10 bg-white/40 opacity-65"
                          : "border-black/15 bg-white/70 hover:border-[#1E2E4F]/50 hover:bg-white"
                    }`}
                    disabled={isDisabled}
                    key={asset.id_asset}
                    onClick={() => {
                      if (isDisabled) return;
                      setSelectedAvatarId(asset.id_asset);
                      setSelectedProfileAvatarId(null);
                      if (formStatus !== "idle") {
                        setFormStatus("idle");
                        setMessage("");
                      }
                    }}
                    type="button"
                  >
                    <AssetGraphic
                      asset={asset}
                      fallbackText={getInitials(asset.nome)}
                      sizeClassName="h-14 w-14 shrink-0 text-lg"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-serif text-lg text-black">
                          {asset.nome}
                        </span>
                        {isSelected ? (
                          <span className="shrink-0 rounded-full bg-[#1E2E4F] px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-white">
                            Selected
                          </span>
                        ) : lockState.isLocked ? (
                          <span className="shrink-0 rounded-full border border-black/15 bg-black/5 px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-black/60">
                            Locked
                          </span>
                        ) : null}
                      </div>

                      <div className="mt-1 flex flex-wrap items-center gap-1.5">
                        {asset.exige_premium ? (
                          <span className="rounded-full border border-amber-500/30 bg-amber-100/80 px-2 py-0.5 font-mono text-[10px] font-semibold text-amber-900">
                            Premium
                          </span>
                        ) : null}
                        {lockState.requiredLevel ? (
                          <span className="rounded-full border border-[#1E2E4F]/20 bg-[#D9E1F1] px-2 py-0.5 font-mono text-[10px] font-medium text-[#1E2E4F]">
                            Level: {formatProfileLevel(lockState.requiredLevel.nome)} ({lockState.requiredLevel.pontos_minimos} pts)
                          </span>
                        ) : null}
                        {!asset.exige_premium && !lockState.requiredLevel ? (
                          <span className="font-mono text-[11px] text-[#556B45]">
                            Available to all readers
                          </span>
                        ) : null}
                      </div>

                      {lockState.reason ? (
                        <p className="mt-1 text-[11px] text-amber-900/90">
                          {lockState.reason}
                        </p>
                      ) : null}
                    </div>
                  </button>
                );
              })}
            </div>
          </fieldset>

          {/* Illustrated Avatar Selector */}
          <fieldset className="border-t border-black/10 pt-6">
            <legend className={labelClassName}>Illustrated Profile Avatar</legend>
            <p className="mt-1 text-xs leading-relaxed text-black/60">
              Choose a portrait. More avatars unlock as you gain reading levels.
            </p>

            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <button
                aria-pressed={selectedProfileAvatarId === null}
                className={`flex items-center gap-3.5 rounded-2xl border p-3.5 text-left transition ${
                  selectedProfileAvatarId === null
                    ? "border-[#1E2E4F] bg-white ring-2 ring-[#1E2E4F]/20 shadow-xs"
                    : "border-black/15 bg-white/70 hover:border-[#1E2E4F]/50 hover:bg-white"
                }`}
                onClick={() => {
                  setSelectedProfileAvatarId(null);
                  if (formStatus !== "idle") {
                    setFormStatus("idle");
                    setMessage("");
                  }
                }}
                type="button"
              >
                <div
                  aria-hidden="true"
                  className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full border border-dashed border-black/25 bg-[#D9E1F1]/60 font-mono text-xs font-semibold text-[#1E2E4F]"
                >
                  —
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-serif text-lg text-black">No illustrated avatar</span>
                    {selectedProfileAvatarId === null ? (
                      <span className="shrink-0 rounded-full bg-[#1E2E4F] px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-white">
                        Selected
                      </span>
                    ) : null}
                  </div>
                  <p className="mt-0.5 font-mono text-[11px] text-[#556B45]">
                    Use your selected platform avatar
                  </p>
                </div>
              </button>

              {sortIllustratedAssets(PROFILE_AVATARS, "avatars").map((avatar) => {
                const isSelected = selectedProfileAvatarId === avatar.id;
                const { locked, requiredLevel, premium } = illustratedAssetState("avatars", avatar.id);
                return (
                  <button
                    aria-pressed={isSelected}
                    disabled={locked}
                    className={`flex items-center gap-3.5 rounded-2xl border p-3.5 text-left transition ${
                      isSelected
                        ? "border-[#1E2E4F] bg-white ring-2 ring-[#1E2E4F]/20 shadow-xs"
                        : "border-black/15 bg-white/70 hover:border-[#1E2E4F]/50 hover:bg-white"
                    }`}
                    key={avatar.id}
                    onClick={() => {
                      setSelectedProfileAvatarId(avatar.id);
                      if (formStatus !== "idle") {
                        setFormStatus("idle");
                        setMessage("");
                      }
                    }}
                    type="button"
                  >
                    <div className="relative h-14 w-14 shrink-0 overflow-hidden rounded-full border border-black/10 bg-[#D9E1F1]">
                      <Image
                        alt=""
                        aria-hidden="true"
                        className="h-full w-full object-cover"
                        height={176}
                        src={avatar.src}
                        unoptimized
                        width={176}
                      />
                      {locked ? <AssetLock level={requiredLevel ?? 1} premium={premium && !savedProfile.is_premium} /> : null}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-serif text-lg text-black">{avatar.label}</span>
                        {isSelected ? (
                          <span className="shrink-0 rounded-full bg-[#1E2E4F] px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-white">
                            Selected
                          </span>
                        ) : null}
                      </div>
                      <p className="mt-0.5 font-mono text-[11px] text-[#556B45]">
                        {premium ? "Premium exclusive" : requiredLevel ? `${locked ? "Unlocks at" : "Unlocked at"} level ${requiredLevel}` : "Unlock information unavailable"}
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>
          </fieldset>

          {/* Profile Ring Selector */}
          <fieldset className="border-t border-black/10 pt-6">
            <legend className={labelClassName}>Profile Ring</legend>
            <p className="mt-1 text-xs leading-relaxed text-black/60">
              Pick a decorative ring. More rings unlock as you gain reading levels.
            </p>

            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <button
                aria-pressed={selectedRingId === null}
                className={`flex items-center gap-3.5 rounded-2xl border p-3.5 text-left transition ${
                  selectedRingId === null
                    ? "border-[#1E2E4F] bg-white ring-2 ring-[#1E2E4F]/20 shadow-xs"
                    : "border-black/15 bg-white/70 hover:border-[#1E2E4F]/50 hover:bg-white"
                }`}
                onClick={() => {
                  setSelectedRingId(null);
                  if (formStatus !== "idle") {
                    setFormStatus("idle");
                    setMessage("");
                  }
                }}
                type="button"
              >
                <div
                  aria-hidden="true"
                  className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full border border-dashed border-black/25 bg-[#D9E1F1]/60 font-mono text-xs font-semibold text-[#1E2E4F]"
                >
                  —
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-serif text-lg text-black">No profile ring</span>
                    {selectedRingId === null ? (
                      <span className="shrink-0 rounded-full bg-[#1E2E4F] px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-white">
                        Selected
                      </span>
                    ) : null}
                  </div>
                  <p className="mt-0.5 font-mono text-[11px] text-[#556B45]">
                    Use the standard avatar outline
                  </p>
                </div>
              </button>

              {sortIllustratedAssets(PROFILE_RINGS, "rings").map((ring) => {
                const isSelected = selectedRingId === ring.id;
                const { locked, requiredLevel, premium, publication } = illustratedAssetState("rings", ring.id);
                return (
                  <button
                    aria-pressed={isSelected}
                    disabled={locked}
                    className={`flex items-center gap-3.5 rounded-2xl border p-3.5 text-left transition ${
                      isSelected
                        ? "border-[#1E2E4F] bg-white ring-2 ring-[#1E2E4F]/20 shadow-xs"
                        : "border-black/15 bg-white/70 hover:border-[#1E2E4F]/50 hover:bg-white"
                    }`}
                    key={ring.id}
                    onClick={() => {
                      setSelectedRingId(ring.id);
                      if (formStatus !== "idle") {
                        setFormStatus("idle");
                        setMessage("");
                      }
                    }}
                    type="button"
                  >
                    <div className="relative h-14 w-14 shrink-0 overflow-hidden rounded-full bg-[#D9E1F1]">
                      <Image
                        alt=""
                        aria-hidden="true"
                        className="h-full w-full object-contain"
                        height={56}
                        src={ring.src}
                        unoptimized
                        width={56}
                      />
                      {locked ? <AssetLock level={requiredLevel ?? 1} premium={premium && !savedProfile.is_premium} publication={publication} /> : null}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-serif text-lg text-black">{ring.label}</span>
                        {isSelected ? (
                          <span className="shrink-0 rounded-full bg-[#1E2E4F] px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-white">
                            Selected
                          </span>
                        ) : null}
                      </div>
                      <p className="mt-0.5 font-mono text-[11px] text-[#556B45]">
                        {publication ? (locked ? "Publish a book to unlock" : "Unlocked by publishing a book") : premium ? "Premium exclusive" : requiredLevel ? `${locked ? "Unlocks at" : "Unlocked at"} level ${requiredLevel}` : "Unlock information unavailable"}
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>
          </fieldset>

          {/* Background Theme Selector */}
          <fieldset className="border-t border-black/10 pt-6">
            <legend className={labelClassName}>Background Theme</legend>
            <p className="mt-1 text-xs leading-relaxed text-black/60">
              Choose a background. More themes unlock as you gain reading levels.
            </p>

            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              <button
                aria-pressed={selectedBackgroundId === null}
                className={`overflow-hidden rounded-2xl border text-left transition ${
                  selectedBackgroundId === null
                    ? "border-[#1E2E4F] bg-white ring-2 ring-[#1E2E4F]/20 shadow-xs"
                    : "border-black/15 bg-white/70 hover:border-[#1E2E4F]/50 hover:bg-white"
                }`}
                onClick={() => {
                  setSelectedBackgroundId(null);
                  if (formStatus !== "idle") {
                    setFormStatus("idle");
                    setMessage("");
                  }
                }}
                type="button"
              >
                <div className="flex aspect-video items-center justify-center bg-[#D9E1F1]">
                  <span className="font-serif text-2xl text-[#1E2E4F]">LivrUSP</span>
                </div>
                <div className="flex items-center justify-between gap-3 p-3.5">
                  <div className="min-w-0">
                    <span className="block truncate font-serif text-lg text-black">Default background</span>
                    <span className="mt-0.5 block font-mono text-[11px] text-[#556B45]">
                      Standard LivrUSP palette
                    </span>
                  </div>
                  {selectedBackgroundId === null ? (
                    <span className="shrink-0 rounded-full bg-[#1E2E4F] px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-white">
                      Selected
                    </span>
                  ) : null}
                </div>
              </button>

              {sortIllustratedAssets(PROFILE_BACKGROUNDS, "backgrounds").map((background) => {
                const isSelected = selectedBackgroundId === background.id;
                const { locked, requiredLevel, premium } = illustratedAssetState("backgrounds", background.id);
                return (
                  <button
                    aria-pressed={isSelected}
                    disabled={locked}
                    className={`overflow-hidden rounded-2xl border text-left transition ${
                      isSelected
                        ? "border-[#1E2E4F] bg-white ring-2 ring-[#1E2E4F]/20 shadow-xs"
                        : "border-black/15 bg-white/70 hover:border-[#1E2E4F]/50 hover:bg-white"
                    }`}
                    key={background.id}
                    onClick={() => {
                      setSelectedBackgroundId(background.id);
                      if (formStatus !== "idle") {
                        setFormStatus("idle");
                        setMessage("");
                      }
                    }}
                    type="button"
                  >
                    <div className="relative aspect-video overflow-hidden bg-[#D9E1F1]">
                      <Image
                        alt=""
                        aria-hidden="true"
                        className="object-cover"
                        fill
                        sizes="(max-width: 640px) 100vw, 420px"
                        src={background.src}
                        unoptimized
                      />
                      {locked ? <AssetLock level={requiredLevel ?? 1} premium={premium && !savedProfile.is_premium} /> : null}
                    </div>
                    <div className="flex items-center justify-between gap-3 p-3.5">
                      <div className="min-w-0">
                        <span className="block truncate font-serif text-lg text-black">
                          {background.label}
                        </span>
                        <span className="mt-0.5 block font-mono text-[11px] text-[#556B45]">
                          {premium ? "Premium exclusive" : requiredLevel ? `${locked ? "Unlocks at" : "Unlocked at"} level ${requiredLevel}` : "Unlock information unavailable"}
                        </span>
                      </div>
                      {isSelected ? (
                        <span className="shrink-0 rounded-full bg-[#1E2E4F] px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-white">
                          Selected
                        </span>
                      ) : null}
                    </div>
                  </button>
                );
              })}
            </div>
          </fieldset>

          {/* Profile Icon Selector */}
          <fieldset className="border-t border-black/10 pt-6">
            <legend className={labelClassName}>Profile Badge Icon</legend>
            <p className="mt-1 text-xs leading-relaxed text-black/60">
              Select a companion badge icon displayed alongside your avatar and username.
            </p>

            <div className="mt-4 grid gap-3 sm:grid-cols-2">
              {/* No Icon Option */}
              <button
                aria-pressed={selectedIconId === null}
                className={`flex items-center gap-3.5 rounded-2xl border p-3.5 text-left transition ${
                  selectedIconId === null
                    ? "border-[#1E2E4F] bg-white ring-2 ring-[#1E2E4F]/20 shadow-xs"
                    : "border-black/15 bg-white/70 hover:border-[#1E2E4F]/50 hover:bg-white"
                }`}
                onClick={() => {
                  setSelectedIconId(null);
                  if (formStatus !== "idle") {
                    setFormStatus("idle");
                    setMessage("");
                  }
                }}
                type="button"
              >
                <div
                  aria-hidden="true"
                  className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl border border-dashed border-black/25 bg-[#D9E1F1]/60 font-mono text-xs font-semibold text-[#1E2E4F]"
                >
                  —
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate font-serif text-lg text-black">
                      No badge icon
                    </span>
                    {selectedIconId === null ? (
                      <span className="shrink-0 rounded-full bg-[#1E2E4F] px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-white">
                        Selected
                      </span>
                    ) : null}
                  </div>
                  <p className="mt-0.5 font-mono text-[11px] text-[#556B45]">
                    Display avatar only
                  </p>
                </div>
              </button>

              {/* Platform Icon Assets */}
              {iconAssets.map((asset) => {
                const lockState = getAssetLockState(asset, savedProfile, levels);
                const isSelected = selectedIconId === asset.id_asset;
                const isDisabled = lockState.isLocked && !isSelected;

                return (
                  <button
                    aria-pressed={isSelected}
                    className={`flex items-center gap-3.5 rounded-2xl border p-3.5 text-left transition ${
                      isSelected
                        ? "border-[#1E2E4F] bg-white ring-2 ring-[#1E2E4F]/20 shadow-xs"
                        : isDisabled
                          ? "cursor-not-allowed border-black/10 bg-white/40 opacity-65"
                          : "border-black/15 bg-white/70 hover:border-[#1E2E4F]/50 hover:bg-white"
                    }`}
                    disabled={isDisabled}
                    key={asset.id_asset}
                    onClick={() => {
                      if (isDisabled) return;
                      setSelectedIconId(asset.id_asset);
                      if (formStatus !== "idle") {
                        setFormStatus("idle");
                        setMessage("");
                      }
                    }}
                    type="button"
                  >
                    <AssetGraphic
                      asset={asset}
                      fallbackText="★"
                      sizeClassName="h-12 w-12 shrink-0 text-base"
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate font-serif text-lg text-black">
                          {asset.nome}
                        </span>
                        {isSelected ? (
                          <span className="shrink-0 rounded-full bg-[#1E2E4F] px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-white">
                            Selected
                          </span>
                        ) : lockState.isLocked ? (
                          <span className="shrink-0 rounded-full border border-black/15 bg-black/5 px-2.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-black/60">
                            Locked
                          </span>
                        ) : null}
                      </div>

                      <div className="mt-1 flex flex-wrap items-center gap-1.5">
                        {asset.exige_premium ? (
                          <span className="rounded-full border border-amber-500/30 bg-amber-100/80 px-2 py-0.5 font-mono text-[10px] font-semibold text-amber-900">
                            Premium
                          </span>
                        ) : null}
                        {lockState.requiredLevel ? (
                          <span className="rounded-full border border-[#1E2E4F]/20 bg-[#D9E1F1] px-2 py-0.5 font-mono text-[10px] font-medium text-[#1E2E4F]">
                            Level: {formatProfileLevel(lockState.requiredLevel.nome)} ({lockState.requiredLevel.pontos_minimos} pts)
                          </span>
                        ) : null}
                        {!asset.exige_premium && !lockState.requiredLevel ? (
                          <span className="font-mono text-[11px] text-[#556B45]">
                            Available to all readers
                          </span>
                        ) : null}
                      </div>

                      {lockState.reason ? (
                        <p className="mt-1 text-[11px] text-amber-900/90">
                          {lockState.reason}
                        </p>
                      ) : null}
                    </div>
                  </button>
                );
              })}
            </div>

            {iconAssets.length === 0 ? (
              <p className="mt-3 font-mono text-[11px] text-black/55">
                Additional badge icons will appear here as new level and seasonal rewards are added.
              </p>
            ) : null}
          </fieldset>

          {/* Additional Reading Metadata Bar */}
          <div className={`flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs text-black/65 ${cardInset}`}>
            <span>
              Active reading time:{" "}
              <strong className="font-semibold text-black">
                {formatReadingTime(stats.activeSeconds)}
              </strong>
            </span>
            <span>
              Genres explored:{" "}
              <strong className="font-semibold text-black">{stats.genresRead}</strong> · Authors read:{" "}
              <strong className="font-semibold text-black">{stats.authorsRead}</strong>
            </span>
          </div>

          {/* Submit & Reset Actions */}
          <div className="flex flex-wrap items-center justify-between gap-4 border-t border-black/10 pt-6">
            <div className="flex flex-wrap items-center gap-3">
              <button
                className="rounded-full bg-[#1E2E4F] px-7 py-2.5 text-xs font-semibold text-white transition hover:bg-[#15223B] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1E2E4F] focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:opacity-60 sm:text-sm"
                disabled={isSubmitting}
                type="submit"
              >
                {isSubmitting ? "Saving changes..." : "Save profile"}
              </button>

              {hasChanges ? (
                <button
                  className="rounded-full border border-black/15 bg-white/75 px-5 py-2.5 text-xs font-semibold text-[#1E2E4F] transition hover:border-[#1E2E4F] hover:bg-white disabled:cursor-not-allowed disabled:opacity-60 sm:text-sm"
                  disabled={isSubmitting}
                  onClick={handleReset}
                  type="button"
                >
                  Discard changes
                </button>
              ) : null}
            </div>

            <p
              aria-live="polite"
              className={`text-sm font-medium ${
                formStatus === "error" ? "text-red-700" : "text-[#3A4B2E]"
              }`}
              role={formStatus === "error" ? "alert" : "status"}
            >
              {message}
            </p>
          </div>
        </form>
      </section>
    </div>
  );
}
