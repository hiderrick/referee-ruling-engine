"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowLeft, Eye, EyeOff, LoaderCircle } from "lucide-react";
import { authClient } from "@/lib/auth-client";

type Mode = "sign-in" | "sign-up";

type AuthFormProps = {
  connectGoogleAfterSignIn?: boolean;
  initialError?: string;
};

export function AuthForm({
  connectGoogleAfterSignIn = false,
  initialError = "",
}: AuthFormProps) {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>("sign-in");
  const [showPassword, setShowPassword] = useState(false);
  const [googleEnabled, setGoogleEnabled] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState(initialError);

  useEffect(() => {
    fetch("/api/auth/config")
      .then((response) => response.json())
      .then((config: { google: boolean }) => setGoogleEnabled(config.google))
      .catch(() => setGoogleEnabled(false));
  }, []);

  async function submit(formData: FormData) {
    setPending(true);
    setError("");

    const email = String(formData.get("email") ?? "").trim();
    const password = String(formData.get("password") ?? "");
    const name = String(formData.get("name") ?? "").trim();

    try {
      const callbackURL =
        mode === "sign-in" && connectGoogleAfterSignIn
          ? "/account?connect=google"
          : "/";
      const result =
        mode === "sign-up"
          ? await authClient.signUp.email({ name, email, password, callbackURL: "/" })
          : await authClient.signIn.email({ email, password, callbackURL });

      if (result.error) {
        setError(result.error.message || "Authentication failed. Try again.");
        setPending(false);
        return;
      }

      router.replace(callbackURL);
      router.refresh();
    } catch {
      setError("Authentication is unavailable. Try again shortly.");
      setPending(false);
    }
  }

  async function signInWithGoogle() {
    setPending(true);
    setError("");
    try {
      const result = await authClient.signIn.social({
        provider: "google",
        callbackURL: "/",
        errorCallbackURL: "/sign-in",
      });
      if (result.error) {
        setError(result.error.message || "Google sign-in failed. Try again.");
        setPending(false);
      }
    } catch {
      setError("Google sign-in is unavailable. Try again shortly.");
      setPending(false);
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center px-4 py-10 sm:px-6">
      <Link href="/" className="mb-6 flex items-center gap-2 self-start font-mono text-xs font-bold uppercase">
        <ArrowLeft className="size-4" aria-hidden="true" />
        Back to review
      </Link>

      <section className="nb-lg bg-paper p-5 sm:p-8">
        <p className="font-mono text-xs font-bold uppercase text-orange">Officials only</p>
        <h1 className="mt-2 font-display text-4xl uppercase leading-none sm:text-5xl">
          {mode === "sign-in" ? "Sign in" : "Create account"}
        </h1>

        <div className="mt-6 grid grid-cols-2 border-3 border-ink" aria-label="Authentication mode">
          {(["sign-in", "sign-up"] as const).map((item) => (
            <button
              key={item}
              type="button"
              aria-pressed={mode === item}
              onClick={() => {
                setMode(item);
                setError("");
              }}
              className={`h-11 font-mono text-xs font-bold uppercase ${
                mode === item ? "bg-ink text-white" : "bg-white text-ink"
              }`}
            >
              {item === "sign-in" ? "Sign in" : "Sign up"}
            </button>
          ))}
        </div>

        {googleEnabled && (
          <button
            type="button"
            disabled={pending}
            onClick={signInWithGoogle}
            className="nb-btn mt-6 flex h-12 w-full items-center justify-center gap-3 bg-white font-bold"
          >
            <span className="font-mono text-lg font-bold text-review" aria-hidden="true">G</span>
            Continue with Google
          </button>
        )}

        {googleEnabled && (
          <div className="my-5 flex items-center gap-3" aria-hidden="true">
            <span className="h-0.5 flex-1 bg-ink/25" />
            <span className="font-mono text-[10px] font-bold uppercase text-ink/50">or use email</span>
            <span className="h-0.5 flex-1 bg-ink/25" />
          </div>
        )}

        <form action={submit} className={googleEnabled ? "" : "mt-6"}>
          {mode === "sign-up" && (
            <label className="mb-4 block">
              <span className="mb-1.5 block font-mono text-xs font-bold uppercase">Name</span>
              <input
                name="name"
                type="text"
                autoComplete="name"
                minLength={2}
                required
                className="nb h-12 w-full bg-white px-3"
              />
            </label>
          )}

          <label className="mb-4 block">
            <span className="mb-1.5 block font-mono text-xs font-bold uppercase">Email address</span>
            <input
              name="email"
              type="email"
              autoComplete="email"
              required
              className="nb h-12 w-full bg-white px-3"
            />
          </label>

          <label className="block">
            <span className="mb-1.5 block font-mono text-xs font-bold uppercase">Password</span>
            <span className="relative block">
              <input
                name="password"
                type={showPassword ? "text" : "password"}
                autoComplete={mode === "sign-in" ? "current-password" : "new-password"}
                minLength={8}
                required
                className="nb h-12 w-full bg-white px-3 pr-12"
              />
              <button
                type="button"
                title={showPassword ? "Hide password" : "Show password"}
                aria-label={showPassword ? "Hide password" : "Show password"}
                onClick={() => setShowPassword((visible) => !visible)}
                className="absolute right-1.5 top-1.5 flex size-9 items-center justify-center"
              >
                {showPassword ? <EyeOff className="size-5" /> : <Eye className="size-5" />}
              </button>
            </span>
          </label>

          {error && (
            <p role="alert" className="mt-4 border-2 border-foul bg-foul/10 p-3 text-sm font-bold text-ink">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={pending}
            className="nb-btn mt-6 flex h-12 w-full items-center justify-center gap-2 bg-orange font-display text-xl uppercase text-white"
          >
            {pending && <LoaderCircle className="size-5 animate-spin" aria-hidden="true" />}
            {mode === "sign-in" ? "Sign in" : "Create account"}
          </button>
        </form>
      </section>
    </main>
  );
}
