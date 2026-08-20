import type { Metadata } from "next";
import { AnalyticsConsent } from "@/components/AnalyticsConsent";
import "./globals.css";

export const metadata: Metadata = {
  title: "AskTheRef — Official NBA Rule Review",
  description:
    "Describe any basketball play and get a citation-backed ruling from the official NBA rulebook. Legal or illegal? Go to the monitor.",
  icons: {
    icon: "/favicon.png",
  },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className="h-full antialiased">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link
          rel="preconnect"
          href="https://fonts.gstatic.com"
          crossOrigin="anonymous"
        />
        <link
          href="https://fonts.googleapis.com/css2?family=Anton&family=Space+Grotesk:wght@400;500;700&family=Space+Mono:wght@400;700&display=swap"
          rel="stylesheet"
        />
      </head>
      <body className="min-h-full flex flex-col font-body">
        {children}
        <AnalyticsConsent />
      </body>
    </html>
  );
}
