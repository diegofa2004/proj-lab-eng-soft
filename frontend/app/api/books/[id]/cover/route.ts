import { NextResponse } from "next/server";

import { getSessionToken, isSameOriginRequest } from "@/app/api/_lib/subscription";
import { getBackendUrl, getBookAccessHeaders } from "@/app/lib/books";

type RouteContext = {
  params: Promise<{ id: string }>;
};

export async function GET(_request: Request, context: RouteContext) {
  const { id } = await context.params;
  const bookId = Number(id);
  if (!Number.isInteger(bookId) || bookId <= 0) {
    return NextResponse.json({ detail: "Invalid book ID." }, { status: 422 });
  }

  try {
    const backendResponse = await fetch(`${getBackendUrl()}/v2/books/${bookId}/cover`, {
      headers: await getBookAccessHeaders(),
      cache: "no-store",
    });
    if (!backendResponse.ok || !backendResponse.body) {
      return NextResponse.json({ detail: "Cover not available." }, { status: backendResponse.status });
    }
    return new NextResponse(backendResponse.body, {
      headers: {
        "Content-Type": backendResponse.headers.get("Content-Type") ?? "image/jpeg",
        "Cache-Control": "private, no-store",
        "Vary": "Cookie",
      },
    });
  } catch {
    return NextResponse.json({ detail: "The catalog service is unavailable." }, { status: 502 });
  }
}

export async function POST(request: Request, context: RouteContext) {
  const bookId = Number((await context.params).id);
  if (!Number.isSafeInteger(bookId) || bookId <= 0) return NextResponse.json({ detail: "Invalid book ID." }, { status: 422 });
  if (!isSameOriginRequest(request)) return NextResponse.json({ detail: "Invalid request origin." }, { status: 403 });
  const token = await getSessionToken();
  if (!token) return NextResponse.json({ detail: "Sign in to upload a cover." }, { status: 401 });
  try {
    const form = await request.formData();
    const file = form.get("file");
    if (!file || typeof file === "string") return NextResponse.json({ detail: "Choose a cover image." }, { status: 422 });
    if (file.size > 5 * 1024 * 1024) return NextResponse.json({ detail: "Cover images must be at most 5 MB." }, { status: 413 });
    const body = new FormData();
    body.append("file", file, file.name);
    const response = await fetch(`${getBackendUrl()}/v2/books/${bookId}/cover`, {
      method: "PUT", headers: { Authorization: `Bearer ${token}` }, body, cache: "no-store",
    });
    if (response.ok) return new NextResponse(null, { status: 204 });
    return new NextResponse(await response.text(), { status: response.status, headers: { "Content-Type": "application/json" } });
  } catch {
    return NextResponse.json({ detail: "The cover upload failed. Please try again." }, { status: 502 });
  }
}
