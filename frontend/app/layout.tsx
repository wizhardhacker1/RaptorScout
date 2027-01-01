import type { Metadata } from "next";
import { headers } from "next/headers";
import localFont from "next/font/local";
import "./globals.css";

const outfit = localFont({
  src: "../public/fonts/Outfit-Variable.ttf",
  variable: "--font-display",
  display: "swap",
});

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "SierraX-RaptorScout",
  description: "Autonomous AI headhunter and hands-off job application platform",
  icons: {
    icon: "/favicon.svg",
    apple: "/apple-touch-icon.png",
  },
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const nonce = (await headers()).get("x-nonce") ?? undefined;
  return (
    <html lang="en" className={outfit.variable}>
      <body className={`${outfit.className} antialiased`} data-nonce={nonce}>
        {children}
      </body>
    </html>
  );
}
