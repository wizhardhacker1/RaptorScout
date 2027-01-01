"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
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
  { href: "/account", label: "Account" },
  { href: "/billing", label: "Billing" },
  { href: "/analytics", label: "Analytics" },
  { href: "/review", label: "Review" },
  { href: "/docs", label: "Docs" },
];

const ADMIN_NAV = { href: "/system", label: "System" };
const AGENTS_NAV = { href: "/admin/agents", label: "Agents" };
const STAFF_NAV = { href: "/admin/users", label: "Users" };
const BILLING_NAV = { href: "/admin/billing", label: "Billing admin" };

export function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [aiBanner, setAiBanner] = useState("");
  const [sessionWarn, setSessionWarn] = useState(false);

  useEffect(() => {
    currentUser().then((u) => {
      if (!u) router.replace("/login");
      else {
        setUser(u);
        if (u.must_change_password && pathname !== "/change-password") router.replace("/change-password");
        const onboardingOpen = ["/onboarding", "/preferences", "/integrations", "/system", "/change-password", "/account", "/admin/users", "/admin/agents", "/billing", "/admin/billing", "/docs"];
        if (u.mfa_enabled && !u.onboarding_complete && !onboardingOpen.includes(pathname)) router.replace("/onboarding");
        if (u.role === "admin") {
          api<{ banner: string }>("/api/admin/ai-status")
            .then((status) => setAiBanner(status.banner || ""))
            .catch(() => setAiBanner(""));
        }
        if (u.trial?.expired) setAiBanner("Trial expired. Auto-apply is paused until billing is set up.");
        api<{ warning: string }>("/api/billing")
          .then((billing) => {
            if (billing.warning) setAiBanner(billing.warning);
          })
          .catch(() => undefined);
      }
    });
  }, [router, pathname]);

  const lastTouch = useRef(0);

  useEffect(() => {
    if (!user) return;
    let idleAt = Date.now() + 30 * 60 * 1000;
    const mark = () => {
      idleAt = Date.now() + 30 * 60 * 1000;
      setSessionWarn(false);
      if (Date.now() - lastTouch.current > 60_000) {
        lastTouch.current = Date.now();
        api("/api/auth/session").catch(() => undefined);
      }
    };
    const events = ["click", "keydown", "mousemove", "scroll"];
    events.forEach((name) => window.addEventListener(name, mark));
    const timer = window.setInterval(() => {
      const left = idleAt - Date.now();
      if (left <= 0) router.replace("/login");
      else if (left <= 120000) setSessionWarn(true);
    }, 5000);
    return () => {
      events.forEach((name) => window.removeEventListener(name, mark));
      window.clearInterval(timer);
    };
  }, [user, router]);

  async function logout() {
    await api("/api/auth/logout", { method: "POST" });
    router.replace("/login");
  }

  return (
    <div className="relative z-10 min-h-screen flex flex-col md:flex-row">
      <aside className="w-full md:w-64 shrink-0 px-6 py-6 md:py-8 flex flex-col gap-6 md:gap-10">
        <Logo />
        <nav className="flex flex-col gap-1">
          {[...NAV, ...(user?.role === "admin" || user?.role === "support" ? [STAFF_NAV, BILLING_NAV] : []), ...(user?.role === "admin" ? [AGENTS_NAV, ADMIN_NAV] : [])].map((item) => {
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
          <div className="flex items-center gap-2">
            {user?.has_avatar ? (
              <img src="/api/auth/avatar" alt="" width={28} height={28} className="rounded-full" />
            ) : (
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-raised text-xs">
                {(user?.full_name || user?.email || "?").slice(0, 2).toUpperCase()}
              </span>
            )}
            <div className="truncate">{user?.email}</div>
          </div>
          <button onClick={logout} className="text-ink underline-offset-4 hover:underline">
            Sign out
          </button>
        </div>
      </aside>
      <main className="flex-1 min-w-0 w-full px-4 py-8 md:px-8 lg:px-14 lg:py-12 max-w-6xl">
        {aiBanner && <p className="mb-6 rounded-2xl border border-raised px-4 py-3 text-sm">{aiBanner}</p>}
        {sessionWarn && (
          <p className="mb-6 rounded-2xl border border-raised px-4 py-3 text-sm">
            Session expiring, stay signed in?
            <button
              className="ml-3 underline"
              onClick={async () => {
                await api("/api/auth/refresh", { method: "POST" });
                setSessionWarn(false);
              }}
            >
              Stay signed in
            </button>
          </p>
        )}
        {children}
      </main>
    </div>
  );
}
