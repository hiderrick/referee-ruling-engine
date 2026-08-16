import { betterAuth } from "better-auth";
import { db } from "@/lib/db";

const googleConfigured = Boolean(
  process.env.GOOGLE_CLIENT_ID && process.env.GOOGLE_CLIENT_SECRET,
);

export const auth = betterAuth({
  appName: "AskTheRef",
  database: db,
  emailAndPassword: {
    enabled: true,
    minPasswordLength: 8,
  },
  socialProviders: googleConfigured
    ? {
        google: {
          clientId: process.env.GOOGLE_CLIENT_ID!,
          clientSecret: process.env.GOOGLE_CLIENT_SECRET!,
        },
      }
    : {},
  session: {
    expiresIn: 60 * 60 * 24 * 30,
    updateAge: 60 * 60 * 24,
  },
  trustedOrigins: [
    "https://ask-the-ref.com",
    "https://www.ask-the-ref.com",
  ],
  advanced: {
    ipAddress: {
      ipAddressHeaders: ["x-real-ip"],
    },
    database: {
      generateId: "uuid",
    },
  },
});

export const isGoogleAuthConfigured = googleConfigured;
