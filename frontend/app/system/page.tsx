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
  const [boards, setBoards] = useState<{ source: string; disabled: boolean; max_per_hour: number; max_per_day: number; respect_robots: boolean; respect_terms: boolean; health: { last_error: string; consecutive_failures: number; login_ok: boolean; selector_ok: boolean; last_run_at: string | null } }[]>([]);
  const [error, setError] = useState("");
  const [aiLabel, setAiLabel] = useState("");

  useEffect(() => {
    api<SystemStatus>("/api/admin/system")
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Unable to load system status"));
    api<{ chain_ok: boolean; items: { id: string; action: string; detail: string }[] }>("/api/admin/activity")
      .then(setActivity)
      .catch(() => setActivity(null));
    api<{ label: string }>("/api/admin/ai-status").then((status) => setAiLabel(status.label)).catch(() => setAiLabel(""));
    api<{ boards: typeof boards }>("/api/admin/boards")
      .then((data) => setBoards(data.boards))
      .catch(() => setBoards([]));
  }, []);

  return (
    <Shell>
      <p className="text-mute text-sm">SierraX-RaptorScout admin</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">System</h1>
      {error && <p className="mt-4">{error}</p>}
      {aiLabel && <p className="mt-4 text-sm">{aiLabel}</p>}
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
          <section className="panel p-6">
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-lg">Board health</h2>
              <button
                className="text-sm underline"
                onClick={async () => {
                  await api("/api/admin/boards/health-check", { method: "POST" });
                  const data = await api<{ boards: typeof boards }>("/api/admin/boards");
                  setBoards(data.boards);
                }}
              >
                Check now
              </button>
            </div>
            <div className="mt-4 space-y-3">
              {boards.map((board) => (
                <div key={board.source} className="border-t border-raised pt-3 text-sm">
                  <div className="flex flex-wrap justify-between gap-2">
                    <span>{board.source}</span>
                    <span className="text-mute">{board.disabled ? "Disabled" : "Enabled"}</span>
                  </div>
                  <p className="text-mute mt-1">
                    Limit {board.max_per_hour}/hour, {board.max_per_day}/day · robots {board.respect_robots ? "on" : "off"} · terms {board.respect_terms ? "on" : "off"}
                  </p>
                  <p className="text-mute">
                    Failures in a row {board.health.consecutive_failures} · login {board.health.login_ok ? "ok" : "failed"} · selectors {board.health.selector_ok ? "ok" : "failed"}
                    {board.health.last_run_at ? ` · ${board.health.last_run_at}` : ""}
                  </p>
                  {board.health.last_error && <p>Last error: {board.health.last_error}</p>}
                  <button
                    className="mt-2 underline"
                    onClick={async () => {
                      await api(`/api/admin/boards/${board.source}`, { method: "PUT", body: JSON.stringify({ disabled: !board.disabled }) });
                      const data = await api<{ boards: typeof boards }>("/api/admin/boards");
                      setBoards(data.boards);
                    }}
                  >
                    {board.disabled ? "Enable board" : "Disable board"}
                  </button>
                </div>
              ))}
            </div>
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
