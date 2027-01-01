"use client";

import { useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { AreaChart, BarChart, EmptyChart } from "@/components/charts";
import { api } from "@/lib/api";

type Analytics = {
  score_distribution: Record<string, number>;
  daily_volume: { date: string; count: number; cap: number }[];
  by_status: Record<string, number>;
  by_source: { key: string; interview_rate: number; offer_rate: number; total: number }[];
  rate_trend: { date: string; interview_rate: number; response_rate: number; submitted: number }[];
  sources: string[];
  hints: string[];
  threshold: number;
  daily_cap: number;
};

export default function AnalyticsPage() {
  const [data, setData] = useState<Analytics | null>(null);
  const [source, setSource] = useState("");
  const [rule, setRule] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const params = new URLSearchParams();
    if (source) params.set("source", source);
    if (rule) params.set("rule", rule);
    api<Analytics>(`/api/analytics?${params.toString()}`)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Unable to load outcomes"));
  }, [source, rule]);

  const bands = Object.entries(data?.score_distribution || {});
  const statuses = Object.entries(data?.by_status || {}).filter(([, count]) => count > 0);
  const sources = data?.by_source || [];
  const trend = data?.rate_trend || [];

  return (
    <Shell>
      <h1 className="font-display text-4xl">Outcomes</h1>
      <div className="mt-6 flex flex-wrap gap-4">
        <label className="text-sm text-mute">
          Board
          <select className="mt-1 block px-3 py-2" value={source} onChange={(e) => setSource(e.target.value)}>
            <option value="">All boards</option>
            {(data?.sources || []).map((item) => (
              <option key={item} value={item}>{item}</option>
            ))}
          </select>
        </label>
        <label className="text-sm text-mute">
          Rule
          <select className="mt-1 block px-3 py-2" value={rule} onChange={(e) => setRule(e.target.value)}>
            <option value="">All rules</option>
            <option value="auto">Auto-submit band</option>
            <option value="review">Review band</option>
            <option value="skip">Skip band</option>
          </select>
        </label>
      </div>
      {error && <p className="mt-4 text-sm">{error}</p>}
      {data && (
        <div className="mt-8 grid gap-6 lg:grid-cols-2">
          <section className="panel p-4">
            <h2 className="font-display text-2xl">Applications over time</h2>
            {data.daily_volume.length ? (
              <AreaChart
                label="Applications over time"
                values={data.daily_volume.map((row) => row.count)}
                labels={data.daily_volume.map((row) => row.date)}
              />
            ) : (
              <EmptyChart message="No applications in this filter yet." />
            )}
          </section>
          <section className="panel p-4">
            <h2 className="font-display text-2xl">Match-score distribution</h2>
            {bands.some(([, count]) => count > 0) ? (
              <BarChart label="Match score distribution" values={bands.map(([, count]) => count)} labels={bands.map(([band]) => band)} />
            ) : (
              <EmptyChart message="No scored applications yet." />
            )}
          </section>
          <section className="panel p-4">
            <h2 className="font-display text-2xl">Funnel by status</h2>
            {statuses.length ? (
              <BarChart
                label="Applications by status"
                values={statuses.map(([, count]) => count)}
                labels={statuses.map(([status]) => ({ action_required: "review", applied: "submitted" }[status] || status))}
              />
            ) : (
              <EmptyChart message="No status counts yet." />
            )}
          </section>
          <section className="panel p-4">
            <h2 className="font-display text-2xl">Outcomes by board</h2>
            {sources.length ? (
              <BarChart
                label="Interview rate by board"
                values={sources.map((row) => Math.round(row.interview_rate * 100))}
                labels={sources.map((row) => row.key)}
              />
            ) : (
              <EmptyChart message="No board outcomes yet." />
            )}
          </section>
          <section className="panel p-4 lg:col-span-2">
            <h2 className="font-display text-2xl">Interview and response rate</h2>
            {trend.length ? (
              <AreaChart
                label="Interview rate trend"
                values={trend.map((row) => Math.round(row.interview_rate * 100))}
                labels={trend.map((row) => row.date)}
              />
            ) : (
              <EmptyChart message="Interview rates appear after applications are submitted." />
            )}
            <p className="mt-3 text-sm text-mute">Daily cap {data.daily_cap}. Auto-submit threshold {data.threshold}%.</p>
            {data.hints.map((hint) => (
              <p key={hint} className="text-sm mt-2">{hint}</p>
            ))}
          </section>
        </div>
      )}
    </Shell>
  );
}
