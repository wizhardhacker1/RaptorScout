"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Role = { title: string; keywords: string[]; seniority: string; source?: string; reason?: string };
type Hub = {
  completeness: { percent: number; sections: Record<string, boolean> };
  target_roles: Role[];
  location: { label: string; work_settings: string[]; radius_miles: number; willing_to_relocate: boolean; relocate_to: string; timezone: string };
  search: { min_pay: number; pay_period: string; job_types: string[]; match_threshold: number; daily_apply_cap: number; auto_apply: boolean; review_mode: string; company_blacklist: string[] };
  resume: { headline: string; skills: string[]; ai_note: string };
  assessment: { summary?: string; strengths?: string[] };
};

export default function ProfilePage() {
  const router = useRouter();
  const [hub, setHub] = useState<Hub | null>(null);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<{ title: string }[]>([]);
  const [suggestions, setSuggestions] = useState<Role[]>([]);
  const [location, setLocation] = useState("");
  const [status, setStatus] = useState("");

  useEffect(() => {
    api<Hub>("/api/profile/hub")
      .then((data) => {
        setHub(data);
        setLocation(data.location.label || "");
      })
      .catch(() => setStatus("Profile is not available yet."));
    api<{ roles: Role[] }>("/api/profile/role-suggestions")
      .then((data) => setSuggestions(data.roles || []))
      .catch(() => setSuggestions([]));
  }, []);

  if (!hub) {
    return (
      <Shell>
        <p>{status || "Loading profile…"}</p>
      </Shell>
    );
  }

  async function save(patch: Record<string, unknown>) {
    const saved = await api<Hub>("/api/profile/hub", { method: "PUT", body: JSON.stringify(patch) });
    setHub(saved);
    setStatus("Saved to My Profile.");
  }

  return (
    <Shell>
      <p className="text-mute text-sm">One applicant profile</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">My Profile</h1>
      <p className="mt-3 text-sm">Profile completeness: {hub.completeness.percent}%</p>
      <div className="mt-2 h-2 rounded-full bg-raised" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={hub.completeness.percent} aria-label="Profile completeness">
        <div className="h-2 rounded-full bg-ink" style={{ width: `${hub.completeness.percent}%` }} />
      </div>
      {status && <p className="mt-3 text-sm">{status}</p>}
      <button
        type="button"
        className="mt-4 rounded-full bg-ink text-bg px-4 py-2 text-sm"
        onClick={async () => {
          await api("/api/onboarding/complete", { method: "POST" });
          router.push("/tracker");
        }}
      >
        Finish and discover jobs
      </button>

      <section className="panel mt-8 p-6 space-y-3">
        <h2 className="text-xl">Resume</h2>
        <p className="text-sm text-mute">Contact, summary, experience, education, certifications, skills, and projects live in the resume builder.</p>
        {hub.resume.headline && <p>{hub.resume.headline}</p>}
        {hub.resume.ai_note && <p className="text-sm">{hub.resume.ai_note}</p>}
        <Link className="underline text-sm" href="/profile/resume">Open resume builder</Link>
      </section>

      <section className="panel mt-6 p-6 space-y-3">
        <h2 className="text-xl">Target roles</h2>
        <p className="text-sm text-mute">One list for discovery and matching. Add a role, optional keywords, and seniority.</p>
        <div className="flex flex-wrap gap-2">
          {hub.target_roles.map((role) => (
            <button
              key={role.title}
              type="button"
              className="rounded-full border px-3 py-1 text-sm"
              onClick={() => save({ target_roles: hub.target_roles.filter((item) => item.title !== role.title) })}
            >
              {role.title}{role.seniority ? ` · ${role.seniority}` : ""} ×
            </button>
          ))}
        </div>
        <input
          className="w-full px-3 py-2"
          placeholder="Cisco network engineer, AI architect, IT manager…"
          value={query}
          onChange={async (e) => {
            setQuery(e.target.value);
            const data = await api<{ results: { title: string }[] }>(`/api/profile/role-search?q=${encodeURIComponent(e.target.value)}`);
            setHits(data.results || []);
          }}
        />
        <div className="flex flex-wrap gap-2">
          {hits.map((hit) => (
            <button key={hit.title} type="button" className="rounded-full border px-3 py-1 text-sm" onClick={() => { setQuery(""); setHits([]); save({ target_roles: [...hub.target_roles, { title: hit.title, keywords: [], seniority: "" }] }); }}>
              Add {hit.title}
            </button>
          ))}
          {query.trim() && !hits.some((hit) => hit.title.toLowerCase() === query.trim().toLowerCase()) && (
            <button type="button" className="rounded-full bg-ink text-bg px-3 py-1 text-sm" onClick={() => save({ target_roles: [...hub.target_roles, { title: query.trim(), keywords: [], seniority: "" }] })}>
              Add “{query.trim()}”
            </button>
          )}
        </div>
        {suggestions.map((role) => (
          <p key={role.title} className="text-sm">
            Suggested: {role.title}. {role.reason}{" "}
            <button type="button" className="underline" onClick={() => save({ target_roles: [...hub.target_roles, role] })}>Accept</button>
          </p>
        ))}
      </section>

      <section className="panel mt-6 p-6 space-y-3">
        <h2 className="text-xl">Location and work setting</h2>
        <label className="block text-sm text-mute">
          ZIP, city, or address
          <input className="mt-1 w-full px-3 py-2" placeholder="ZIP, city, or address" value={location} onChange={(e) => setLocation(e.target.value)} />
          <span className="mt-1 block text-xs">Used only to find jobs near you. Street address is not stored.</span>
        </label>
        <div className="flex flex-wrap gap-2">
          {["remote", "hybrid", "on-site"].map((item) => (
            <button
              key={item}
              type="button"
              className={`rounded-full border px-3 py-1 text-sm ${hub.location.work_settings.includes(item) ? "bg-ink text-bg" : ""}`}
              onClick={() => {
                const current = hub.location.work_settings;
                save({ work_settings: current.includes(item) ? current.filter((value) => value !== item) : [...current, item] });
              }}
            >
              {item}
            </button>
          ))}
        </div>
        <label className="block text-sm text-mute">
          Commute radius: {hub.location.radius_miles} miles
          <input className="mt-1 w-full" type="range" min={0} max={100} value={hub.location.radius_miles} onChange={(e) => save({ radius_miles: Number(e.target.value) })} />
        </label>
        <label className="text-sm flex items-center gap-2">
          <input type="checkbox" checked={hub.location.willing_to_relocate} onChange={(e) => save({ willing_to_relocate: e.target.checked })} /> Willing to relocate
        </label>
        <input className="w-full px-3 py-2" placeholder="Time zone for remote roles" defaultValue={hub.location.timezone} onBlur={(e) => save({ timezone: e.target.value })} />
        <button type="button" className="rounded-full bg-ink text-bg px-4 py-2 text-sm" onClick={() => save({ location_query: location })}>Save location</button>
      </section>

      <section className="panel mt-6 p-6 space-y-3">
        <h2 className="text-xl">Assessment</h2>
        <p className="text-sm">{hub.assessment.summary || "No behavioral assessment saved yet."}</p>
        <Link className="underline text-sm" href="/profile/resume#assessment">Open assessment</Link>
      </section>

      <section className="panel mt-6 p-6 space-y-3">
        <h2 className="text-xl">Job search and auto-apply</h2>
        <label className="block text-sm text-mute">
          Minimum pay
          <input type="number" className="mt-1 w-full px-3 py-2" defaultValue={hub.search.min_pay} onBlur={(e) => save({ min_pay: Number(e.target.value) })} />
        </label>
        <label className="block text-sm text-mute">
          Match threshold
          <input type="number" className="mt-1 w-full px-3 py-2" defaultValue={hub.search.match_threshold} onBlur={(e) => save({ match_threshold: Number(e.target.value) })} />
        </label>
        <label className="block text-sm text-mute">
          Daily apply cap
          <input type="number" className="mt-1 w-full px-3 py-2" defaultValue={hub.search.daily_apply_cap} onBlur={(e) => save({ daily_apply_cap: Number(e.target.value) })} />
        </label>
        <label className="text-sm flex items-center gap-2">
          <input type="checkbox" checked={hub.search.auto_apply} onChange={(e) => save({ auto_apply: e.target.checked })} /> Auto-apply
        </label>
        <button
          type="button"
          className="rounded-full bg-ink text-bg px-4 py-2 text-sm"
          onClick={() => save({ min_pay: hub.search.min_pay, match_threshold: hub.search.match_threshold, daily_apply_cap: hub.search.daily_apply_cap })}
        >
          Save search settings
        </button>
      </section>
    </Shell>
  );
}
