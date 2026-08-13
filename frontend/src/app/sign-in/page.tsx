import { redirect } from "next/navigation";
import { headers } from "next/headers";
import { AuthForm } from "./AuthForm";
import { auth } from "@/lib/auth";

export default async function SignInPage() {
  const session = await auth.api.getSession({ headers: await headers() });

  if (session) {
    redirect("/");
  }

  return (
    <>
      <div className="ref-stripes h-3 w-full border-b-4 border-ink" />
      <AuthForm />
    </>
  );
}
