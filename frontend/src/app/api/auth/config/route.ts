import { isGoogleAuthConfigured } from "@/lib/auth";

export function GET() {
  return Response.json({ google: isGoogleAuthConfigured });
}
