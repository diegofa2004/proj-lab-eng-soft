import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { getBackendUrl } from "@/app/lib/books";
import { accessTokenCookieName } from "@/app/lib/session";

const ACTIONS = new Set(["add_point", "remove_point", "level_up", "level_down"]);

export async function POST(request: Request) {
  const token = (await cookies()).get(accessTokenCookieName)?.value;
  if (!token) return NextResponse.json({ detail: "Please sign in." }, { status: 401 });

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return NextResponse.json({ detail: "Invalid request body." }, { status: 400 });
  }
  const action = (body as { action?: unknown } | null)?.action;
  if (typeof action !== "string" || !ACTIONS.has(action)) {
    return NextResponse.json({ detail: "Invalid progression action." }, { status: 422 });
  }

  try {
    const response = await fetch(`${getBackendUrl()}/v2/me/demo/progression`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ action }),
      cache: "no-store",
    });
    return new NextResponse(await response.text(), {
      status: response.status,
      headers: { "Content-Type": "application/json" },
    });
  } catch {
    return NextResponse.json({ detail: "Progression controls are unavailable." }, { status: 502 });
  }
}
