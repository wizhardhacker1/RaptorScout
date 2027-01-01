"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type AppRow = {
  id: string;
  status: string;
  match_score: number;
  match_explanation: string[];
  action_reason: string;
  pdf_object_key: string;
  interview_prep: { questions?: string[] };
  interview_probability?: { score: number; band: string; label: string; reasons?: string[] };
  applied_by_agent?: string;
  matched_profile?: string;
  matched_role?: string;
  job: { title: string; company: string; source: string; location: string; apply_label?: string; source_label?: string; listing_url?: string };
};

const COLUMNS = [
  { id: "queued", label: "Queued" },
  { id: "applied", label: "Submitted" },
  { id: "viewed", label: "Viewed" },
  { id: "action_required", label: "Action Required" },
  { id: "needs_login", label: "Needs login (extension coming)" },
  { id: "interview", label: "Interview" },
  { id: "offer", label: "Offer" },
  { id: "hired", label: "Hired" },
  { id: "rejected", label: "Rejected" },
  { id: "withdrawn", label: "Withdrawn" },
];

export default function TrackerPage() {
  const [apps, setApps] = useState<AppRow[]>([]);
  const [view, setView] = useState<"cards" | "table">("cards");
  const [filter, setFilter] = useState("action_required");
  const [error, setError] = useState("");
  const [feeType, setFeeType] = useState("");
  const router = useRouter();

  async function load() {
    const rows = await api<AppRow[]>("/api/applications");
    setApps(rows);
    setFilter((current) => {
      if (current !== "action_required") return current;
      return rows.some((row) => row.status === "action_required") ? "action_required" : "all";
    });
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch
    load()
      .then(async () => {
        if (sessionStorage.getItem("rs_discover") !== "1") return;
        sessionStorage.removeItem("rs_discover");
        try {
          await api("/api/jobs/discover", { method: "POST" });
          await load();
        } catch {
          // Discovery can wait. Onboarding is already complete, so the tracker stays reachable.
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load"));
    api<{ enabled: boolean; fee_type: string }>("/api/billing/terms")
      .then((terms) => setFeeType(terms.enabled ? terms.fee_type : ""))
      .catch(() => setFeeType(""));
  }, []);

  const counts = useMemo(() => {
    const next: Record<string, number> = { all: apps.length };
    for (const col of COLUMNS) next[col.id] = apps.filter((app) => app.status === col.id).length;
    return next;
  }, [apps]);

  const tabs = COLUMNS.filter((col) => (counts[col.id] || 0) > 0 || col.id === filter);
  const visible = filter === "all" ? apps : apps.filter((app) => app.status === filter);

  async function discover() {
    await api("/api/jobs/discover", { method: "POST" });
    await load();
  }

  async function approve(id: string) {
    await api(`/api/applications/${id}/approve`, { method: "POST" });
    await load();
  }

  async function markHired(id: string) {
    let firstMonthSalaryCents: number | null = null;
    if (feeType === "percent") {
      const raw = window.prompt("First-month salary in dollars");
      if (!raw) return;
      firstMonthSalaryCents = Math.round(Number(raw) * 100);
    }
    try {
      await api(`/api/applications/${id}/hired`, {
        method: "POST",
        body: JSON.stringify({ first_month_salary_cents: firstMonthSalaryCents }),
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not mark hired");
    }
  }

  function card(app: AppRow) {
    return (
      <article
        key={app.id}
        className="panel p-4 min-w-0 break-words"
        style={{
          borderColor:
            app.interview_probability?.band === "high"
              ? "#3DDC97"
              : app.interview_probability?.band === "possible"
                ? "#F0C14A"
                : app.interview_probability?.band === "low"
                  ? "#F0A0A0"
                  : undefined,
        }}
      >
        <div className="text-sm text-mute">{app.job.company}</div>
        <h2 className="text-lg mt-1">{app.job.title}</h2>
        {(app.matched_role || app.matched_profile) && <p className="text-sm mt-1">Matched role: {app.matched_role || app.matched_profile}</p>}
        {app.job.source_label && (
          <p className="text-sm mt-1">
            {app.job.listing_url ? <a className="underline" href={app.job.listing_url}>{app.job.source_label}</a> : app.job.source_label}
          </p>
        )}
        {app.job.apply_label && <p className="text-sm mt-2">{app.job.apply_label}</p>}
        {app.status === "needs_login" && <p className="text-sm mt-2">Needs login (extension coming)</p>}
        {app.applied_by_agent && <p className="text-sm mt-2">Applied by: {app.applied_by_agent}</p>}
        <div className="text-3xl mt-3">{app.match_score}</div>
        {app.interview_probability?.label && (
          <p className="mt-2 text-sm">
            Interview estimate: {app.interview_probability.label} ({app.interview_probability.score}/100). This is an estimate, not a prediction.
          </p>
        )}
        {(app.interview_probability?.reasons || []).slice(0, 2).map((reason) => (
          <p key={reason} className="text-xs text-mute mt-1">{reason}</p>
        ))}
        <p className="text-xs text-mute mt-2">{(app.match_explanation || []).slice(0, 2).join(" ")}</p>
        {app.action_reason && <p className="text-xs mt-2">{app.action_reason}</p>}
        {app.pdf_object_key && (
          <button onClick={() => router.push(`/applications/${app.id}/materials`)} className="mt-3 text-sm underline">
            View submitted materials
          </button>
        )}
        {app.status === "action_required" && app.action_reason === "quality_review" && (
          <button onClick={() => approve(app.id)} className="mt-3 block bg-ink text-bg px-3 py-1 text-sm">
            Approve submit
          </button>
        )}
        {app.status === "offer" && (
          <button onClick={() => markHired(app.id)} className="mt-3 block text-sm underline">
            Offer accepted / Hired
          </button>
        )}
        {["applied", "viewed", "interview", "offer"].includes(app.status) && (
          <select
            className="mt-3 block text-sm w-full"
            defaultValue=""
            onChange={async (e) => {
              const status = e.target.value;
              if (!status) return;
              if (status === "hired") {
                await markHired(app.id);
                return;
              }
              await api(`/api/applications/${app.id}/status`, { method: "POST", body: JSON.stringify({ status }) });
              await load();
            }}
          >
            <option value="">Update status</option>
            <option value="viewed">Viewed</option>
            <option value="interview">Interview</option>
            <option value="offer">Offer</option>
            {app.status === "offer" && <option value="hired">Hired</option>}
            <option value="rejected">Rejected</option>
            <option value="withdrawn">Withdrawn</option>
          </select>
        )}
      </article>
    );
  }

  return (
    <Shell>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-mute text-sm">Applications</p>
          <h1 className="font-display text-4xl md:text-5xl mt-2 tracking-tight">Your pipeline</h1>
        </div>
        <div className="flex gap-2">
          <button onClick={() => setView(view === "cards" ? "table" : "cards")} className="rounded-full border border-raised px-4 py-2 text-sm">
            {view === "cards" ? "Table" : "Cards"}
          </button>
          <button onClick={discover} className="rounded-full bg-ink text-bg px-4 py-2 text-sm">
            Discover jobs
          </button>
        </div>
      </div>
      <div className="mt-6 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setFilter("all")}
          className={`rounded-full px-3 py-1.5 text-sm ${filter === "all" ? "bg-ink text-bg" : "border border-raised"}`}
        >
          All {counts.all || 0}
        </button>
        {tabs.map((col) => (
          <button
            key={col.id}
            type="button"
            onClick={() => setFilter(col.id)}
            className={`rounded-full px-3 py-1.5 text-sm ${filter === col.id ? "bg-ink text-bg" : "border border-raised"}`}
          >
            {col.label} {counts[col.id] || 0}
          </button>
        ))}
      </div>
      {error && <p className="mt-4">{error}</p>}
      {view === "cards" ? (
        filter === "all" ? (
          <div className="mt-6 space-y-8">
            {COLUMNS.filter((col) => (counts[col.id] || 0) > 0).map((col) => (
              <section key={col.id}>
                <h2 className="text-sm text-mute mb-3">{col.label}</h2>
                <div className="grid gap-4 [grid-template-columns:repeat(auto-fill,minmax(min(100%,280px),1fr))]">
                  {apps.filter((app) => app.status === col.id).map(card)}
                </div>
              </section>
            ))}
            {apps.length === 0 && <p className="text-sm text-mute">No applications yet.</p>}
          </div>
        ) : (
          <div className="mt-6 grid gap-4 [grid-template-columns:repeat(auto-fill,minmax(min(100%,280px),1fr))]">
            {visible.map(card)}
            {visible.length === 0 && <p className="text-sm text-mute">No applications in this status.</p>}
          </div>
        )
      ) : (
        <div className="mt-8 overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-mute text-left">
              <tr>
                <th className="py-2">Role</th>
                <th>Company</th>
                <th>Score</th>
                <th>Status</th>
                <th>PDF</th>
              </tr>
            </thead>
            <tbody>
              {apps.map((app) => (
                <tr key={app.id} className="border-t border-raised">
                  <td className="py-3">{app.job.title}</td>
                  <td>{app.job.company}</td>
                  <td>{app.match_score}</td>
                  <td>{app.status}</td>
                  <td>
                    {app.pdf_object_key && (
                      <button onClick={() => router.push(`/applications/${app.id}/materials`)} className="underline">
                        Open
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Shell>
  );
}
