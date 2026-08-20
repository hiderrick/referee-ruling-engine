import { headers } from "next/headers";
import { redirect } from "next/navigation";
import { AccountConnections } from "./AccountConnections";
import { auth, isGoogleAuthConfigured } from "@/lib/auth";
import { getAuthErrorMessage } from "@/lib/auth-errors";

type AccountPageProps = {
  searchParams: Promise<{
    connect?: string | string[];
    connected?: string | string[];
    error?: string | string[];
  }>;
};

function first(value: string | string[] | undefined) {
  return Array.isArray(value) ? value[0] : value;
}

export default async function AccountPage({ searchParams }: AccountPageProps) {
  const requestHeaders = await headers();
  const session = await auth.api.getSession({ headers: requestHeaders });

  if (!session) {
    redirect("/sign-in");
  }

  const [accounts, params] = await Promise.all([
    auth.api.listUserAccounts({ headers: requestHeaders }),
    searchParams,
  ]);
  const googleLinked = accounts.some((account) => account.providerId === "google");

  return (
    <>
      <div className="ref-stripes h-3 w-full border-b-4 border-ink" />
      <AccountConnections
        email={session.user.email}
        googleEnabled={isGoogleAuthConfigured}
        googleLinked={googleLinked}
        initialError={getAuthErrorMessage(first(params.error))}
        showConnectPrompt={first(params.connect) === "google"}
        showConnectedMessage={first(params.connected) === "google"}
      />
    </>
  );
}
