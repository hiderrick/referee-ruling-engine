import { redirect } from "next/navigation";
import { headers } from "next/headers";
import { AuthForm } from "./AuthForm";
import { auth } from "@/lib/auth";
import { getAuthErrorMessage } from "@/lib/auth-errors";

type SignInPageProps = {
  searchParams: Promise<{ error?: string | string[] }>;
};

export default async function SignInPage({ searchParams }: SignInPageProps) {
  const session = await auth.api.getSession({ headers: await headers() });

  if (session) {
    redirect("/");
  }

  const rawError = (await searchParams).error;
  const errorCode = Array.isArray(rawError) ? rawError[0] : rawError;

  return (
    <>
      <div className="ref-stripes h-3 w-full border-b-4 border-ink" />
      <AuthForm
        connectGoogleAfterSignIn={errorCode === "account_not_linked"}
        initialError={getAuthErrorMessage(errorCode)}
      />
    </>
  );
}
