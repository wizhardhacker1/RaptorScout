"use client";

import { useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type SystemStatus = {
  version: string;
  commit: string;
  github: { repo: string; release: { tag?: string; name?: string } | null; tag: string | null; error: string | null };
  advisories: Record<string, unknown>;
  update_command: string;
  notes: string;
};

export default function SystemPage() {
  const [data, setData] = useState<SystemStatus | null>(null);
  const [activity, setActivity] = useState<{ chain_ok: boolean; items: { id: string; action: string; detail: string }[] } | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<SystemStatus>("/api/admin/system")
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Unable to load system status"));
    api<{ chain_ok: boolean; items: { id: string; action: string; detail: string }[] }>("/api/admin/activity")
      .then(setActivity)
      .catch(() => setActivity(null));
  }, []);

  return (
    <Shell>
      <p className="text-mute text-sm">SierraX-RaptorScout admin</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">System</h1>
      {error && <p className="mt-4">{error}</p>}
      {data && (
        <div className="mt-8 space-y-4">
          <section className="panel p-6">
            <div className="text-sm text-mute">Running version</div>
            <div className="text-3xl mt-1">{data.version}</div>
            <div className="text-sm text-mute mt-3">Commit</div>
            <div className="font-mono text-sm mt-1 break-all">{data.commit}</div>
          </section>
          <section className="panel p-6">
            <div className="text-sm text-mute">Latest GitHub release / tag</div>
            <div className="mt-2">
              {data.github.release?.tag || data.github.tag || data.github.error || "No release published"}
            </div>
          </section>
          <section className="panel p-6">
            <div className="text-sm text-mute">Dependency advisory report</div>
            <pre className="mt-3 text-xs overflow-auto whitespace-pre-wrap">{JSON.stringify(data.advisories, null, 2)}</pre>
          </section>
          <section className="panel p-6">
            <div className="text-sm text-mute">Update command</div>
            <pre className="mt-3 text-sm">{data.update_command}</pre>
            <p className="text-xs text-mute mt-3">{data.notes}</p>
          </section>
          {activity && (
            <section className="panel p-6">
              <div className="text-sm text-mute">Audit activity</div>
              <p className="mt-2 text-sm">{activity.chain_ok ? "Hash chain verified" : "Hash chain mismatch"}</p>
              <div className="mt-3 space-y-2">
                {activity.items.slice(0, 20).map((item) => (
                  <div key={item.id} className="text-sm">
                    {item.action}: <span className="text-mute">{item.detail}</span>
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </Shell>
  );
}
