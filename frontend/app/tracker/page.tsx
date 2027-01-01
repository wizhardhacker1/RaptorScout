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
  job: { title: string; company: string; source: string; location: string };
};

const COLUMNS = [
  { id: "queued", label: "Queued" },
  { id: "applied", label: "Submitted" },
  { id: "viewed", label: "Viewed" },
  { id: "action_required", label: "Action Required" },
  { id: "interview", label: "Interview" },
  { id: "offer", label: "Offer" },
  { id: "hired", label: "Hired" },
  { id: "rejected", label: "Rejected" },
  { id: "withdrawn", label: "Withdrawn" },
];

export default function TrackerPage() {
  const [apps, setApps] = useState<AppRow[]>([]);
  const [view, setView] = useState<"kanban" | "table">("kanban");
  const [error, setError] = useState("");
  const [feeType, setFeeType] = useState("");
  const router = useRouter();

  async function load() {
    const rows = await api<AppRow[]>("/api/applications");
    setApps(rows);
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch
    load().catch((err) => setError(err instanceof Error ? err.message : "Failed to load"));
    api<{ enabled: boolean; fee_type: string }>("/api/billing/terms")
      .then((terms) => setFeeType(terms.enabled ? terms.fee_type : ""))
      .catch(() => setFeeType(""));
  }, []);

  const counts = useMemo(() => {
    const c: Record<string, number> = {};
    for (const col of COLUMNS) c[col.id] = apps.filter((a) => a.status === col.id).length;
    return c;
  }, [apps]);

  async function discover() {
    await api("/api/jobs/discover", { method: "POST" });
    await load();
  }

  async function approve(id: string) {
    await api(`/api/applications/${id}/approve`, { method: "POST" });
    await load();
  }

  async function openPdf(id: string) {
    router.push(`/applications/${id}/materials`);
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

  return (
    <Shell>
      <div className="flex items-end justify-between gap-6">
        <div>
          <p className="text-mute text-sm">Applications</p>
          <h1 className="font-display text-5xl mt-2 tracking-tight">Your pipeline</h1>
        </div>
        <div className="flex gap-2">
          <button onClick={() => setView(view === "kanban" ? "table" : "kanban")} className="rounded-full border border-raised px-4 py-2 text-sm">
            {view === "kanban" ? "Table" : "Kanban"}
          </button>
          <button onClick={discover} className="rounded-full bg-ink text-bg px-4 py-2 text-sm">
            Discover jobs
          </button>
        </div>
      </div>
      <div className="mt-8 grid grid-cols-4 gap-4">
        {COLUMNS.map((col) => (
          <div key={col.id} className="panel p-4">
            <div className="font-display text-4xl">{counts[col.id] || 0}</div>
            <div className="text-sm text-mute mt-1">{col.label}</div>
          </div>
        ))}
      </div>
      {error && <p className="mt-4">{error}</p>}
      {view === "kanban" ? (
        <div className="mt-8 flex gap-4 overflow-x-auto pb-4 items-start">
          {COLUMNS.map((col) => (
            <div key={col.id} className="w-72 shrink-0 space-y-3">
              <h2 className="text-sm text-mute">{col.label}</h2>
              {apps
                .filter((a) => a.status === col.id)
                .map((app) => (
                  <article key={app.id} className="panel p-4">
                    <div className="text-sm text-mute">{app.job.company}</div>
                    <h2 className="text-lg mt-1">{app.job.title}</h2>
                    <div className="text-3xl mt-3">{app.match_score}</div>
                    <p className="text-xs text-mute mt-2">{(app.match_explanation || []).slice(0, 2).join(" ")}</p>
                    {app.action_reason && <p className="text-xs mt-2">{app.action_reason}</p>}
                    {app.pdf_object_key && (
                      <button onClick={() => openPdf(app.id)} className="mt-3 text-sm underline">
                        View submitted materials
                      </button>
                    )}
                    {app.status === "action_required" && app.action_reason === "quality_review" && (
                      <button onClick={() => approve(app.id)} className="mt-3 block bg-ink text-bg px-3 py-1 text-sm">
                        Approve submit
                      </button>
                    )}
                    {["applied", "viewed", "interview", "offer"].includes(app.status) && app.status === "offer" ? (
                      <button onClick={() => markHired(app.id)} className="mt-3 block text-sm underline">
                        Offer accepted / Hired
                      </button>
                    ) : null}
                    {["applied", "viewed", "interview", "offer"].includes(app.status) && (
                      <select
                        className="mt-3 block text-sm"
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
                    {app.interview_prep?.questions && (
                      <ul className="mt-3 text-xs text-mute list-disc pl-4">
                        {app.interview_prep.questions.slice(0, 2).map((q) => (
                          <li key={q}>{q}</li>
                        ))}
                      </ul>
                    )}
                  </article>
                ))}
            </div>
          ))}
        </div>
      ) : (
        <table className="mt-8 w-full text-sm">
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
                    <button onClick={() => openPdf(app.id)} className="underline">
                      Open
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Shell>
  );
}
