import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";
import { customerIdForUser, getStripe } from "@/lib/billing";

export const runtime = "nodejs";

export async function POST(request: NextRequest) {
  const session = await auth.api.getSession({ headers: request.headers });
  if (!session?.user) {
    return NextResponse.json({ detail: "Authentication required." }, { status: 401 });
  }
  const customerId = await customerIdForUser(session.user.id);
  if (!customerId) {
    return NextResponse.json({ detail: "No billing account found." }, { status: 404 });
  }
  const portal = await getStripe().billingPortal.sessions.create({
    customer: customerId,
    return_url: `${request.nextUrl.origin}/pricing`,
  });
  return NextResponse.json({ url: portal.url });
}
