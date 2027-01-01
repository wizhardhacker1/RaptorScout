"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Resume = {
  full_name?: string;
  headline?: string;
  email?: string;
  phone?: string;
  location?: string;
  summary_html?: string;
  skills?: string[];
  metrics?: string[];
  experience?: { title?: string; company?: string; dates?: string; bullets?: string[] }[];
  education?: { school?: string; degree?: string; dates?: string }[];
};

type Review = {
  tailored_resume: Resume;
  cover_letter: string;
  job: { title: string; company: string };
};

function textFromHtml(html: string) {
  return html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
}

export default function MaterialsPage() {
  const params = useParams<{ id: string }>();
  const [review, setReview] = useState<Review | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Review>(`/api/applications/${params.id}/review`)
      .then(setReview)
      .catch((err) => setError(err instanceof Error ? err.message : "Materials are not available"));
  }, [params.id]);

  const resume = review?.tailored_resume || {};
  const name = resume.full_name || resume.headline || "Candidate";

  return (
    <Shell>
      <div className="flex items-end justify-between gap-4">
        <div>
          <p className="text-mute text-sm">Submitted materials</p>
          <h1 className="font-display text-4xl mt-2 tracking-tight">
            {review ? `${review.job.title} at ${review.job.company}` : "Application materials"}
          </h1>
        </div>
        <a className="rounded-full bg-ink text-bg px-4 py-2 text-sm" href={`/api/applications/${params.id}/pdf/download`}>
          Download PDF
        </a>
      </div>
      {error && <p className="mt-4 text-sm">{error}</p>}
      {review && (
        <div className="mt-8 space-y-8">
          <article className="bg-white text-black px-10 py-10 rounded-sm shadow-none">
            <h2 className="text-3xl tracking-tight">{name}</h2>
            <p className="mt-1 text-base">{resume.headline}</p>
            <p className="mt-1 text-sm text-neutral-600">
              {[resume.email, resume.phone, resume.location].filter(Boolean).join(" · ")}
            </p>
            <h3 className="mt-8 text-xs tracking-[0.16em] uppercase border-b border-black pb-1">Summary</h3>
            <p className="mt-3 text-sm leading-6">{textFromHtml(resume.summary_html || "") || "None listed."}</p>
            <h3 className="mt-8 text-xs tracking-[0.16em] uppercase border-b border-black pb-1">Experience</h3>
            {(resume.experience || []).map((item, index) => (
              <section key={`${item.title}-${index}`} className="mt-4">
                <div className="flex justify-between gap-4">
                  <p className="font-medium">{item.title}</p>
                  <p className="text-sm text-neutral-600">{item.dates}</p>
                </div>
                <p className="text-sm text-neutral-700">{item.company}</p>
                <ul className="mt-2 list-disc pl-5 text-sm leading-6">
                  {(item.bullets || []).map((bullet) => (
                    <li key={bullet}>{bullet}</li>
                  ))}
                </ul>
              </section>
            ))}
            <h3 className="mt-8 text-xs tracking-[0.16em] uppercase border-b border-black pb-1">Education</h3>
            {(resume.education || []).map((item, index) => (
              <p key={`${item.school}-${index}`} className="mt-3 text-sm">
                <span className="font-medium">{item.school || item.degree}</span>
                {item.school && item.degree ? ` · ${item.degree}` : ""}
                {item.dates ? ` · ${item.dates}` : ""}
              </p>
            ))}
            <h3 className="mt-8 text-xs tracking-[0.16em] uppercase border-b border-black pb-1">Skills</h3>
            <p className="mt-3 text-sm leading-6">{(resume.skills || []).join(" · ") || "None listed."}</p>
            {(resume.metrics || []).length > 0 && (
              <>
                <h3 className="mt-8 text-xs tracking-[0.16em] uppercase border-b border-black pb-1">Selected results</h3>
                <ul className="mt-3 list-disc pl-5 text-sm leading-6">
                  {(resume.metrics || []).map((metric) => (
                    <li key={metric}>{metric}</li>
                  ))}
                </ul>
              </>
            )}
          </article>
          <article className="bg-white text-black px-10 py-10 rounded-sm">
            <h2 className="text-3xl tracking-tight">{name}</h2>
            <p className="mt-1 text-sm text-neutral-600">
              {[resume.email, resume.phone, resume.location].filter(Boolean).join(" · ")}
            </p>
            <p className="mt-8 text-sm">
              {review.job.company} · {review.job.title}
            </p>
            <p className="mt-6 text-sm leading-6">Dear {review.job.company} hiring team,</p>
            <p className="mt-4 text-sm leading-6 whitespace-pre-wrap">{review.cover_letter || "No cover letter text was generated."}</p>
            <p className="mt-6 text-sm leading-6">
              Sincerely,
              <br />
              {name}
            </p>
          </article>
        </div>
      )}
    </Shell>
  );
}
