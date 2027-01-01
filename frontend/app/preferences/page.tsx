"use client";

import { FormEvent, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Prefs = {
  target_titles: string[];
  remote_only: boolean;
  locations: string[];
  min_salary: number;
  company_blacklist: string[];
  board_opt_out: string[];
  match_threshold: number;
  daily_apply_cap: number;
  greenhouse_boards: string[];
  lever_companies: string[];
  ashby_boards: string[];
  auto_apply: boolean;
  review_queue_enabled: boolean;
  review_mode: string;
  auto_submit_threshold: number;
  review_floor: number;
  career_profiles?: string[];
  location_label?: string;
  location_query?: string;
  work_settings?: string[];
  willing_to_relocate?: boolean;
  relocate_to?: string;
  timezone?: string;
  radius_miles?: number;
};

export default function PreferencesPage() {
  const [prefs, setPrefs] = useState<Prefs | null>(null);
  const [status, setStatus] = useState("");
  const [summary, setSummary] = useState<{ auto_submitted: number; sent_to_review: number; skipped: number; reasons: Record<string, number>; rules: Record<string, string> } | null>(null);
  const [preview, setPreview] = useState("");

  useEffect(() => {
    api<Prefs>("/api/preferences").then((data) => setPrefs({ ...data, board_opt_out: data.board_opt_out || [] }));
    api<{ auto_submitted: number; sent_to_review: number; skipped: number; reasons: Record<string, number>; rules: Record<string, string> }>("/api/preferences/automation")
      .then(setSummary)
      .catch(() => setSummary(null));
  }, []);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!prefs) return;
    try {
      const saved = await api<Prefs>("/api/preferences", { method: "PUT", body: JSON.stringify(prefs) });
      setPrefs(saved);
      setStatus("Saved");
    } catch (err) {
      setStatus(err instanceof Error ? err.message : "Save failed");
    }
  }

  if (!prefs) {
    return (
      <Shell>
        <p>Loading preferences…</p>
      </Shell>
    );
  }

  return (
    <Shell>
      <p className="text-mute text-sm">Targeting</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">Job preferences</h1>
      {summary && (
        <section className="panel mt-6 p-4 text-sm space-y-1">
          <h2 className="text-lg">Last 7 days</h2>
          <p>{summary.auto_submitted} auto-submitted, {summary.sent_to_review} sent to review, {summary.skipped} skipped.</p>
          <p className="text-mute">{summary.rules.below_floor} {summary.rules.review_band} {summary.rules.auto_band}</p>
          {Object.entries(summary.reasons).map(([reason, count]) => (
            <p key={reason} className="text-mute">{reason}: {count}</p>
          ))}
        </section>
      )}
      <form onSubmit={onSubmit} className="panel mt-8 p-6 grid grid-cols-1 md:grid-cols-2 gap-4">
        <label className="col-span-2 text-sm text-mute">
          Target titles
          <input className="mt-1 w-full px-3 py-2" value={prefs.target_titles.join(", ")} onChange={(e) => setPrefs({ ...prefs, target_titles: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} />
        </label>
        <label className="text-sm text-mute">
          Min salary
          <input type="number" className="mt-1 w-full px-3 py-2" value={prefs.min_salary} onChange={(e) => setPrefs({ ...prefs, min_salary: Number(e.target.value) })} />
        </label>
        <label className="text-sm text-mute">
          Match threshold
          <input type="number" className="mt-1 w-full px-3 py-2" value={prefs.match_threshold} onChange={(e) => setPrefs({ ...prefs, match_threshold: Number(e.target.value) })} />
        </label>
        <label className="text-sm text-mute">
          Daily apply cap
          <input type="number" className="mt-1 w-full px-3 py-2" value={prefs.daily_apply_cap} onChange={(e) => setPrefs({ ...prefs, daily_apply_cap: Number(e.target.value) })} />
        </label>
        <label className="text-sm text-mute">
          Company do-not-apply list
          <input className="mt-1 w-full px-3 py-2" value={prefs.company_blacklist.join(", ")} onChange={(e) => setPrefs({ ...prefs, company_blacklist: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} />
        </label>
        <label className="text-sm text-mute">
          Board do-not-apply list
          <input className="mt-1 w-full px-3 py-2" value={(prefs.board_opt_out || []).join(", ")} onChange={(e) => setPrefs({ ...prefs, board_opt_out: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} />
        </label>
        <label className="text-sm text-mute">
          Greenhouse boards
          <input className="mt-1 w-full px-3 py-2" value={prefs.greenhouse_boards.join(", ")} onChange={(e) => setPrefs({ ...prefs, greenhouse_boards: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} />
        </label>
        <label className="text-sm text-mute">
          Lever companies
          <input className="mt-1 w-full px-3 py-2" value={prefs.lever_companies.join(", ")} onChange={(e) => setPrefs({ ...prefs, lever_companies: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} />
        </label>
        <label className="text-sm text-mute">
          Ashby boards
          <input className="mt-1 w-full px-3 py-2" value={prefs.ashby_boards.join(", ")} onChange={(e) => setPrefs({ ...prefs, ashby_boards: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} />
        </label>
        <div className="col-span-2 text-sm text-mute space-y-2">
          <p>Career profiles</p>
          <div className="flex flex-wrap gap-2">
            {["Software", "Healthcare", "Operations", "Education", "Trades"].map((item) => (
              <button
                key={item}
                type="button"
                className={`rounded-full border px-3 py-1 ${(prefs.career_profiles || []).includes(item) ? "bg-ink text-bg" : ""}`}
                onClick={() => {
                  const current = prefs.career_profiles || [];
                  setPrefs({ ...prefs, career_profiles: current.includes(item) ? current.filter((value) => value !== item) : [...current, item] });
                }}
              >
                {item}
              </button>
            ))}
          </div>
        </div>
        <label className="col-span-2 text-sm text-mute">
          Location
          <input className="mt-1 w-full px-3 py-2" placeholder="ZIP, city, or address" value={prefs.location_query ?? prefs.location_label ?? ""} onChange={(e) => setPrefs({ ...prefs, location_query: e.target.value })} />
          <span className="mt-1 block text-xs">ZIP, city, or address; used only to find jobs near you. Street address is not stored.</span>
        </label>
        <div className="col-span-2 flex flex-wrap gap-2">
          {["remote", "hybrid", "on-site"].map((item) => (
            <button
              key={item}
              type="button"
              className={`rounded-full border px-3 py-1 text-sm ${(prefs.work_settings || []).includes(item) ? "bg-ink text-bg" : ""}`}
              onClick={() => {
                const current = prefs.work_settings || [];
                setPrefs({ ...prefs, work_settings: current.includes(item) ? current.filter((value) => value !== item) : [...current, item] });
              }}
            >
              {item}
            </button>
          ))}
        </div>
        <label className="text-sm text-mute">
          Commute radius: {prefs.radius_miles ?? 25} miles
          <input className="mt-1 w-full" type="range" min={0} max={100} value={prefs.radius_miles ?? 25} onChange={(e) => setPrefs({ ...prefs, radius_miles: Number(e.target.value) })} />
        </label>
        <label className="text-sm text-mute flex items-center gap-2">
          <input type="checkbox" checked={Boolean(prefs.willing_to_relocate)} onChange={(e) => setPrefs({ ...prefs, willing_to_relocate: e.target.checked })} /> Willing to relocate
        </label>
        {prefs.willing_to_relocate && (
          <input className="px-3 py-2" placeholder="Relocate to city, state, or ZIP" value={prefs.relocate_to || ""} onChange={(e) => setPrefs({ ...prefs, relocate_to: e.target.value })} />
        )}
        <label className="text-sm text-mute">
          Time zone for remote roles
          <input className="mt-1 w-full px-3 py-2" value={prefs.timezone || ""} onChange={(e) => setPrefs({ ...prefs, timezone: e.target.value })} />
        </label>
        <label className="text-sm text-mute flex items-center gap-2">
          <input type="checkbox" checked={prefs.remote_only} onChange={(e) => setPrefs({ ...prefs, remote_only: e.target.checked })} /> Remote only
        </label>
        <label className="text-sm text-mute">
          Review mode
          <select className="mt-1 w-full px-3 py-2" value={prefs.review_mode || "auto"} onChange={(e) => setPrefs({ ...prefs, review_mode: e.target.value })}>
            <option value="auto">Auto-approve (default)</option>
            <option value="always">Review everything</option>
            <option value="never">Never auto-submit</option>
          </select>
        </label>
        <label className="text-sm text-mute">
          Auto-submit at or above
          <input type="number" className="mt-1 w-full px-3 py-2" value={prefs.auto_submit_threshold ?? 85} onChange={(e) => setPrefs({ ...prefs, auto_submit_threshold: Number(e.target.value) })} />
          <span className="mt-1 block text-xs">Scores at or above this auto-submit when checks pass.</span>
        </label>
        <label className="text-sm text-mute">
          Skip below
          <input type="number" className="mt-1 w-full px-3 py-2" value={prefs.review_floor ?? 70} onChange={(e) => setPrefs({ ...prefs, review_floor: Number(e.target.value) })} />
          <span className="mt-1 block text-xs">Scores below this are skipped. Scores between the two need approval.</span>
        </label>
        <label className="text-sm text-mute flex items-center gap-2 col-span-2">
          <input type="checkbox" checked={prefs.auto_apply} onChange={(e) => setPrefs({ ...prefs, auto_apply: e.target.checked })} /> Enable auto-apply (requires MFA)
        </label>
        <button className="rounded-full bg-ink text-bg px-5 py-2">Save preferences</button>
        <button
          type="button"
          className="rounded-full border border-raised px-5 py-2"
          onClick={async () => {
            const result = await api<{ would_auto_submit: number; would_review: number; would_skip: number }>(
              "/api/preferences/dry-run",
              { method: "POST", body: JSON.stringify(prefs) },
            );
            setPreview(`Dry run, not saved: ${result.would_auto_submit} would auto-submit, ${result.would_review} would need review, ${result.would_skip} would be skipped.`);
          }}
        >
          Preview rules
        </button>
        {status && <span className="text-sm text-mute self-center">{status}</span>}
        {preview && <p className="md:col-span-2 text-sm">{preview}</p>}
      </form>
    </Shell>
  );
}
