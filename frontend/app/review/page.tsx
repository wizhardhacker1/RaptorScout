"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Row = {
  id: string;
  match_score: number;
  action_reason: string;
  job: { title: string; company: string };
};

export default function ReviewQueuePage() {
  const [rows, setRows] = useState<Row[]>([]);

  async function load() {
    setRows(await api<Row[]>("/api/applications/review-queue"));
  }

  useEffect(() => {
    api<Row[]>("/api/applications/review-queue").then(setRows).catch(() => setRows([]));
  }, []);

  return (
    <Shell>
      <h1 className="font-display text-4xl">Review queue</h1>
      <p className="mt-3 text-sm text-mute">Borderline matches wait here for approve, skip, or edit.</p>
      <ul className="mt-8 space-y-3">
        {rows.map((row) => (
          <li key={row.id} className="panel p-4">
            <div>{row.job.title} at {row.job.company}</div>
            <div className="text-sm text-mute">Score {row.match_score}. {row.action_reason}</div>
            <div className="mt-2 flex gap-3 text-sm">
              <button className="underline" onClick={async () => { await api(`/api/applications/${row.id}/review/approve`, { method: "POST" }); await load(); }}>Approve</button>
              <button className="underline" onClick={async () => { await api(`/api/applications/${row.id}/review/reject`, { method: "POST" }); await load(); }}>Skip</button>
              <Link className="underline" href={`/applications/${row.id}/review`}>Edit</Link>
            </div>
          </li>
        ))}
      </ul>
    </Shell>
  );
}
