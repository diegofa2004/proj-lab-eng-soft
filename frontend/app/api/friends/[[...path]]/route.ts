import { NextResponse } from "next/server";
import { forwardWritingRequest } from "@/app/api/_lib/writing";

type Context = { params: Promise<{ path?: string[] }> };

async function forward(request: Request, context: Context, method: "GET" | "POST" | "DELETE") {
  const segments = (await context.params).path ?? [];
  const path = segments.join("/");
  const valid = method === "GET"
    ? path === "" || path === "search" || /^\d+\/profile$/.test(path)
    : method === "POST" ? /^\d+(\/accept)?$/.test(path) : /^\d+$/.test(path);
  if (!valid) return NextResponse.json({ detail: "Invalid friends request." }, { status: 404 });
  const query = path === "search" ? `?${new URL(request.url).searchParams.toString()}` : "";
  return forwardWritingRequest(request, `/v2/friends${path ? `/${path}` : ""}${query}`, method);
}
export const GET = (request: Request, context: Context) => forward(request, context, "GET");
export const POST = (request: Request, context: Context) => forward(request, context, "POST");
export const DELETE = (request: Request, context: Context) => forward(request, context, "DELETE");
