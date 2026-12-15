import { auth } from "@/lib/auth";
import { limitBody } from "@/lib/body-limit";
import { toNextJsHandler } from "better-auth/next-js";

const handlers = toNextJsHandler(auth);

export const GET = handlers.GET;

export async function POST(request: Request) {
  const limited = await limitBody(request);
  if (!limited) {
    return Response.json({ message: "Request body is too large." }, { status: 413 });
  }
  return handlers.POST(limited);
}
