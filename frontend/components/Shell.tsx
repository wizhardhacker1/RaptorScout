"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Logo } from "./Logo";
import { api, currentUser, type User } from "@/lib/api";

const NAV = [
  { href: "/tracker", label: "Applications" },
  { href: "/resume", label: "Resume" },
  { href: "/preferences", label: "Preferences" },
  { href: "/integrations", label: "Integrations" },
  { href: "/watchlist", label: "Watchlist" },
  { href: "/sources", label: "Sources" },
  { href: "/vault", label: "Vault" },
  { href: "/activity", label: "Activity" },
  { href: "/notifications", label: "Notifications" },
  { href: "/onboarding", label: "Onboarding" },
  { href: "/bookmark", label: "Bookmarklet" },
];

const ADMIN_NAV = { href: "/system", label: "System" };

export function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [aiBanner, setAiBanner] = useState("");

  useEffect(() => {
    currentUser().then((u) => {
      if (!u) router.replace("/login");
      else {
        setUser(u);
        if (u.must_change_password && pathname !== "/change-password") router.replace("/change-password");
        const onboardingOpen = ["/onboarding", "/preferences", "/integrations", "/system", "/change-password"];
        if (u.mfa_enabled && !u.onboarding_complete && !onboardingOpen.includes(pathname)) router.replace("/onboarding");
        if (u.role === "admin") {
          api<{ banner: string }>("/api/admin/ai-status")
            .then((status) => setAiBanner(status.banner || ""))
            .catch(() => setAiBanner(""));
        }
      }
    });
  }, [router, pathname]);

  async function logout() {
    await api("/api/auth/logout", { method: "POST" });
    router.replace("/login");
  }

  return (
    <div className="relative z-10 min-h-screen flex">
      <aside className="w-64 shrink-0 px-6 py-8 flex flex-col gap-10">
        <Logo />
        <nav className="flex flex-col gap-1">
          {[...NAV, ...(user?.role === "admin" ? [ADMIN_NAV] : [])].map((item) => {
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`rounded-full px-4 py-2.5 text-sm ${active ? "bg-ink text-bg" : "text-mute hover:text-ink hover:bg-surface"}`}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>
        <div className="mt-auto text-sm text-mute space-y-3">
          <div className="truncate">{user?.email}</div>
          <button onClick={logout} className="text-ink underline-offset-4 hover:underline">
            Sign out
          </button>
        </div>
      </aside>
      <main className="flex-1 px-8 py-10 lg:px-14 lg:py-12 max-w-6xl">
        {aiBanner && <p className="mb-6 rounded-2xl border border-raised px-4 py-3 text-sm">{aiBanner}</p>}
        {children}
      </main>
    </div>
  );
}
