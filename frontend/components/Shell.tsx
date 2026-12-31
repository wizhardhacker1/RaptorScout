"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Logo } from "./Logo";
import { api, currentUser, type User } from "@/lib/api";

const NAV = [
  { href: "/tracker", label: "Flight plan" },
  { href: "/resume", label: "Resume" },
  { href: "/preferences", label: "Preferences" },
  { href: "/notifications", label: "Signals" },
  { href: "/onboarding", label: "Onboarding" },
];

const ADMIN_NAV = { href: "/system", label: "System" };

export function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);

  useEffect(() => {
    currentUser().then((u) => {
      if (!u) router.replace("/login");
      else setUser(u);
    });
  }, [router]);

  async function logout() {
    await api("/api/auth/logout", { method: "POST" });
    router.replace("/login");
  }

  return (
    <div className="min-h-screen flex">
      <aside className="w-60 shrink-0 border-r border-raised bg-surface/80 backdrop-blur-sm px-5 py-8 flex flex-col gap-8">
        <Logo />
        <nav className="flex flex-col gap-1">
          {[...NAV, ...(user?.role === "admin" ? [ADMIN_NAV] : [])].map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`px-3 py-2 text-sm tracking-wide ${active ? "bg-raised text-ink" : "text-mute hover:text-ink"}`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
        <div className="mt-auto text-xs text-mute space-y-2">
          <div>{user?.email}</div>
          <button onClick={logout} className="text-ink underline-offset-4 hover:underline">
            Sign out
          </button>
        </div>
      </aside>
      <main className="flex-1 px-10 py-10 max-w-6xl">{children}</main>
    </div>
  );
}
