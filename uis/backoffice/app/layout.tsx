import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import { Suspense } from "react";
import AuthGuard from "@/components/auth-guard";
import NavBar from "@/components/nav-bar";
import { TelemetryProvider } from "@/lib/telemetry-provider";
import { reportWebVitals } from "@/lib/web-vitals";
import type { WebVitalMetric } from "@/lib/web-vitals";
import Loading from "./loading";
import "./globals.css";

export { reportWebVitals };
export type { WebVitalMetric };

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
  display: "swap",
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
  display: "swap",
});

export const metadata: Metadata = {
  title: "Nexova | People & Talent",
  description: "Nexova's internal workspace for the Executive Assistant search.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html
      lang="en"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
      </head>
      <body className="min-h-full flex flex-col">
              <TelemetryProvider>
                <AuthGuard>
                  <Suspense fallback={<Loading />}>
                    <NavBar />
                    <main className="flex-1">{children}</main>
                  </Suspense>
                </AuthGuard>
              </TelemetryProvider>
      </body>
    </html>
  );
}
