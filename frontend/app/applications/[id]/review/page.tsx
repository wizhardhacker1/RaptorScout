"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Review = {
  match_score: number;
  quality_notes: string;
  cover_letter: string;
  match_breakdown: { rules?: { rule: string; result: string; detail: string }[] };
  job: { title: string; company: string };
};

export default function ReviewPage() {
  const params = useParams<{ id: string }>();
  const [review, setReview] = useState<Review | null>(null);

  useEffect(() => {
    api<Review>(`/api/applications/${params.id}/review`).then(setReview).catch(() => setReview(null));
  }, [params.id]);

  return (
    <Shell>
      <p className="text-mute text-sm">Review</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">{review ? `${review.job.title} at ${review.job.company}` : "Application review"}</h1>
      {review && (
        <div className="mt-8 space-y-4">
          <p>Score {review.match_score}. {review.quality_notes}</p>
          <ul className="space-y-2">
            {(review.match_breakdown.rules || []).map((rule) => (
              <li key={rule.rule} className="panel p-3 text-sm">{rule.rule}: {rule.result}. {rule.detail}</li>
            ))}
          </ul>
          <button className="rounded-full bg-ink text-bg px-4 py-2" onClick={() => api(`/api/applications/${params.id}/review/approve`, { method: "POST" })}>
            Approve and submit
          </button>
        </div>
      )}
    </Shell>
  );
}
