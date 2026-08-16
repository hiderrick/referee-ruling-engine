import { redirect } from "next/navigation";
import { headers } from "next/headers";
import { AuthForm } from "./AuthForm";
import { auth } from "@/lib/auth";

export default async function SignInPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string }>;
}) {
  const session = await auth.api.getSession({ headers: await headers() });
  const requestedNext = (await searchParams).next;
  const nextPath =
    requestedNext?.startsWith("/") && !requestedNext.startsWith("//")
      ? requestedNext
      : "/";

  if (session) {
    redirect(nextPath);
  }

  return (
    <>
      <div className="ref-stripes h-3 w-full border-b-4 border-ink" />
      <AuthForm nextPath={nextPath} />
    </>
  );
}
