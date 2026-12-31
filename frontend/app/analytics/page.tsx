"use client";

import { useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Analytics = {
  score_distribution: Record<string, number>;
  daily_volume: { date: string; count: number; cap: number }[];
  outcomes_by_band: Record<string, { interview_rate: number; offer_rate: number; total: number }>;
  by_source: { key: string; interview_rate: number; offer_rate: number; total: number }[];
  hints: string[];
  threshold: number;
  daily_cap: number;
};

export default function AnalyticsPage() {
  const [data, setData] = useState<Analytics | null>(null);

  useEffect(() => {
    api<Analytics>("/api/analytics").then(setData).catch(() => setData(null));
  }, []);

  return (
    <Shell>
      <h1 className="font-display text-4xl">Outcomes</h1>
      {data && (
        <div className="mt-8 space-y-6">
          <section className="panel p-4">
            <h2 className="font-display text-2xl">Match-score distribution</h2>
            {Object.entries(data.score_distribution).map(([band, count]) => (
              <p key={band} className="text-sm mt-2">{band}: {count}</p>
            ))}
          </section>
          <section className="panel p-4">
            <h2 className="font-display text-2xl">Daily volume vs cap {data.daily_cap}</h2>
            {data.daily_volume.map((row) => (
              <p key={row.date} className="text-sm mt-2">{row.date}: {row.count} / {row.cap}</p>
            ))}
          </section>
          <section className="panel p-4">
            <h2 className="font-display text-2xl">Interview and offer rates</h2>
            {Object.entries(data.outcomes_by_band).map(([band, row]) => (
              <p key={band} className="text-sm mt-2">{band}: interview {row.interview_rate}, offer {row.offer_rate}</p>
            ))}
            {data.by_source.map((row) => (
              <p key={row.key} className="text-sm mt-2">{row.key}: interview {row.interview_rate}, offer {row.offer_rate}</p>
            ))}
          </section>
          <section className="panel p-4">
            <h2 className="font-display text-2xl">Tuning hints</h2>
            <p className="text-sm text-mute mt-2">Threshold {data.threshold}%. Cap {data.daily_cap}.</p>
            {data.hints.map((hint) => (
              <p key={hint} className="text-sm mt-2">{hint}</p>
            ))}
          </section>
        </div>
      )}
    </Shell>
  );
}
