"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Row = {
  id: string;
  match_score: number;
  action_reason: string;
  quality_notes: string;
  job: { title: string; company: string };
};

export default function ReviewQueuePage() {
  const [rows, setRows] = useState<Row[]>([]);
  const [picked, setPicked] = useState<string[]>([]);
  const [note, setNote] = useState("");

  async function load() {
    setRows(await api<Row[]>("/api/applications/review-queue"));
    setPicked([]);
  }

  useEffect(() => {
    api<Row[]>("/api/applications/review-queue").then(setRows).catch(() => setRows([]));
  }, []);

  return (
    <Shell>
      <h1 className="font-display text-4xl">Review queue</h1>
      <p className="mt-3 text-sm text-mute">Applications that need a person: borderline scores, quality checks, or a paused board. Approve, reject, or edit the materials.</p>
      <div className="mt-4 flex gap-3">
        <button
          className="rounded-full bg-ink text-bg px-4 py-2 text-sm"
          onClick={async () => {
            const result = await api<{ approved: string[] }>("/api/applications/review/bulk-approve", {
              method: "POST",
              body: JSON.stringify({ application_ids: picked }),
            });
            setNote(`Approved ${result.approved.length}.`);
            await load();
          }}
        >
          Approve selected
        </button>
        {note && <p className="text-sm self-center">{note}</p>}
      </div>
      <ul className="mt-8 space-y-3">
        {rows.map((row) => (
          <li key={row.id} className="panel p-4">
            <label className="flex items-start gap-3">
              <input
                type="checkbox"
                checked={picked.includes(row.id)}
                onChange={(e) => setPicked(e.target.checked ? [...picked, row.id] : picked.filter((id) => id !== row.id))}
              />
              <span>
                <span className="block">{row.job.title} at {row.job.company}</span>
                <span className="block text-sm text-mute">Score {row.match_score}. {row.action_reason || "Needs review"}{row.quality_notes ? ` · ${row.quality_notes}` : ""}</span>
              </span>
            </label>
            <div className="mt-2 flex gap-3 text-sm">
              <button className="underline" onClick={async () => { await api(`/api/applications/${row.id}/review/approve`, { method: "POST" }); await load(); }}>Approve</button>
              <button className="underline" onClick={async () => { await api(`/api/applications/${row.id}/review/reject`, { method: "POST" }); await load(); }}>Reject</button>
              <Link className="underline" href={`/applications/${row.id}/review`}>Edit materials</Link>
              <Link className="underline" href={`/applications/${row.id}/materials`}>View materials</Link>
            </div>
          </li>
        ))}
        {rows.length === 0 && <li className="text-sm text-mute">Nothing is waiting for review.</li>}
      </ul>
    </Shell>
  );
}
