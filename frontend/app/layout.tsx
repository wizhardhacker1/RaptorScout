import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "RaptorScout",
  description: "Autonomous AI headhunter and hands-off job application platform",
  icons: {
    icon: "/favicon.svg",
    apple: "/apple-touch-icon.png",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="antialiased">{children}</body>
    </html>
  );
}
