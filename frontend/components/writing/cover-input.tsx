"use client";

export async function uploadCover(bookId: number, file: File): Promise<void> {
  const body = new FormData();
  body.append("file", file);
  const response = await fetch(`/api/books/${bookId}/cover`, { method: "POST", body });
  if (!response.ok) {
    const data = await response.json().catch(() => null) as { detail?: string } | null;
    throw new Error(data?.detail ?? "Could not upload the cover.");
  }
}

export default function CoverInput({ onChange, required = false }: { onChange: (file: File | null) => void; required?: boolean }) {
  return (
    <label className="block text-sm font-semibold text-black/75">
      Cover image {required ? "(required)" : "(JPEG, PNG, or WebP)"}
      <input
        accept="image/jpeg,image/png,image/webp"
        className="mt-2 block w-full text-sm file:mr-3 file:rounded-full file:border-0 file:bg-[#1E2E4F] file:px-4 file:py-2 file:font-semibold file:text-white"
        onChange={(event) => onChange(event.target.files?.[0] ?? null)}
        type="file"
      />
      <span className="mt-1 block text-xs font-normal text-black/60">JPEG, PNG, or WebP · up to 5 MB</span>
    </label>
  );
}
