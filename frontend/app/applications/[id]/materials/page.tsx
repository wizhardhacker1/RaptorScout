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
  certifications?: string[];
  projects?: { name?: string; bullets?: string[] }[];
  ai_note?: string;
  resume_source?: string;
  experience?: { title?: string; company?: string; location?: string; dates?: string; bullets?: string[] }[];
  education?: { school?: string; degree?: string; dates?: string }[];
  requirements_match?: { text?: string; status?: string; evidence?: string; level?: string }[];
};

type Review = {
  tailored_resume: Resume;
  cover_letter: string;
  resume_source?: string;
  account_name?: string;
  account_email?: string;
  can_regenerate?: boolean;
  generated_from?: { version_number?: number | null; generated_at?: string };
  job: { title: string; company: string };
};

function textFromHtml(html: string) {
  return html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
}

export default function MaterialsPage() {
  const params = useParams<{ id: string }>();
  const [review, setReview] = useState<Review | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    setReview(await api<Review>(`/api/applications/${params.id}/review`));
  }

  useEffect(() => {
    api<Review>(`/api/applications/${params.id}/review`)
      .then(setReview)
      .catch((err) => setError(err instanceof Error ? err.message : "Materials are not available"));
  }, [params.id]);

  const resume = review?.tailored_resume || {};
  const name = review?.account_name || resume.full_name || "Candidate";
  const contact = [review?.account_email || resume.email, resume.phone, resume.location].filter(Boolean).join(" · ");
  const source = review?.resume_source || resume.resume_source || "";
  const summary = textFromHtml(resume.summary_html || "");
  const skills = (resume.skills || []).filter((skill) => skill.trim());
  const experience = (resume.experience || []).filter((item) => item.title || item.company || item.dates || (item.bullets || []).some((bullet) => bullet.trim()));
  const projects = (resume.projects || []).filter((item) => item.name || (item.bullets || []).some((bullet) => bullet.trim()));
  const certifications = (resume.certifications || []).filter((item) => item.trim());
  const metrics = (resume.metrics || []).filter((metric) => metric.trim());
  const education = (resume.education || []).filter((item) => item.school || item.degree || item.dates);
  const coverLetter = (review?.cover_letter || "").trim();

  return (
    <Shell>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-mute text-sm">Submitted materials</p>
          <h1 className="font-display text-4xl mt-2 tracking-tight">
            {review ? `${review.job.title} at ${review.job.company}` : "Application materials"}
          </h1>
          {source && <p className="mt-2 text-sm text-mute">Source: {source}</p>}
          {review?.generated_from?.generated_at && (
            <p className="mt-2 text-sm text-mute">
              Generated from resume version {review.generated_from.version_number ?? "current"} at {new Date(review.generated_from.generated_at).toLocaleString()}
            </p>
          )}
          {resume.ai_note && <p className="mt-2 text-sm">{resume.ai_note}</p>}
        </div>
        <div className="flex gap-3">
          {review?.can_regenerate && (
            <button
              className="rounded-full border border-raised px-4 py-2 text-sm"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  await api(`/api/applications/${params.id}/review/regenerate`, { method: "POST" });
                  await load();
                } catch (err) {
                  setError(err instanceof Error ? err.message : "Could not regenerate materials");
                } finally {
                  setBusy(false);
                }
              }}
            >
              Regenerate
            </button>
          )}
          <a className="rounded-full bg-ink text-bg px-4 py-2 text-sm" href={`/api/applications/${params.id}/pdf/download`}>
            Download PDF
          </a>
        </div>
      </div>
      {error && <p className="mt-4 text-sm">{error}</p>}
      {review && (resume.requirements_match || []).length > 0 && (
        <section className="panel mt-6 p-4 space-y-2">
          <h2 className="text-lg">Requirements match</h2>
          {(resume.requirements_match || []).map((item) => (
            <p key={`${item.text}-${item.status}`} className="text-sm">
              {item.status === "met" ? "Met" : item.status === "partial" ? "Partially met" : "Gap"}: {item.text}
              {item.evidence ? ` — ${item.evidence}` : ""}
            </p>
          ))}
        </section>
      )}
      {review && (
        <div className="mt-8 space-y-8">
          <article className="bg-white text-black overflow-visible">
            <header className="bg-black text-white px-8 py-6">
              <h2 className="text-3xl tracking-tight">{name}</h2>
              <p className="mt-1">{resume.headline}</p>
              <p className="mt-1 text-sm text-neutral-200">{contact}</p>
            </header>
            <div className="h-1 bg-black" />
            <div className="px-8 py-8">
              {summary && (
                <>
                  <h3 className="text-xs tracking-[0.16em] uppercase border-b border-black pb-1">Summary</h3>
                  <p className="mt-3 text-sm leading-6">{summary}</p>
                </>
              )}
              {skills.length > 0 && (
                <>
                  <h3 className="mt-8 text-xs tracking-[0.16em] uppercase border-b border-black pb-1">Skills</h3>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {skills.map((skill) => (
                      <span key={skill} className="rounded-full border border-black px-3 py-1 text-sm">{skill}</span>
                    ))}
                  </div>
                </>
              )}
              {experience.length > 0 && (
                <>
                  <h3 className="mt-8 text-xs tracking-[0.16em] uppercase border-b border-black pb-1">Experience</h3>
                  {experience.map((item, index) => (
                    <section key={`${item.title}-${index}`} className="mt-4">
                      <div className="flex justify-between gap-4">
                        <div>
                          <p className="font-medium">{item.title}</p>
                          <p className="text-sm text-neutral-700">{[item.company, item.location].filter(Boolean).join(" · ")}</p>
                        </div>
                        <p className="text-sm text-neutral-600 whitespace-nowrap">{item.dates}</p>
                      </div>
                      <ul className="mt-2 list-disc pl-5 text-sm leading-6">
                        {(item.bullets || []).filter((bullet) => bullet.trim()).map((bullet) => (
                          <li key={bullet}>{bullet}</li>
                        ))}
                      </ul>
                    </section>
                  ))}
                </>
              )}
              {projects.length > 0 && (
                <>
                  <h3 className="mt-8 text-xs tracking-[0.16em] uppercase border-b border-black pb-1">Projects</h3>
                  {projects.map((item, index) => (
                    <section key={`${item.name}-${index}`} className="mt-4">
                      <p className="font-medium">{item.name}</p>
                      <ul className="mt-2 list-disc pl-5 text-sm leading-6">
                        {(item.bullets || []).filter((bullet) => bullet.trim()).map((bullet) => <li key={bullet}>{bullet}</li>)}
                      </ul>
                    </section>
                  ))}
                </>
              )}
              {certifications.length > 0 && (
                <>
                  <h3 className="mt-8 text-xs tracking-[0.16em] uppercase border-b border-black pb-1">Certifications</h3>
                  <p className="mt-3 text-sm">{certifications.join(" · ")}</p>
                </>
              )}
              {metrics.length > 0 && (
                <>
                  <h3 className="mt-8 text-xs tracking-[0.16em] uppercase border-b border-black pb-1">Selected results</h3>
                  <ul className="mt-3 list-disc pl-5 text-sm leading-6">
                    {metrics.map((metric) => <li key={metric}>{metric}</li>)}
                  </ul>
                </>
              )}
              {education.length > 0 && (
                <>
                  <h3 className="mt-8 text-xs tracking-[0.16em] uppercase border-b border-black pb-1">Education</h3>
                  {education.map((item, index) => (
                    <div key={`${item.school}-${index}`} className="mt-3 flex justify-between gap-4 text-sm">
                      <p>
                        <span className="font-medium">{item.school || item.degree}</span>
                        {item.school && item.degree ? ` · ${item.degree}` : ""}
                      </p>
                      <p className="text-neutral-600 whitespace-nowrap">{item.dates}</p>
                    </div>
                  ))}
                </>
              )}
            </div>
          </article>
          {coverLetter && (
            <article className="bg-white text-black overflow-visible">
              <header className="bg-black text-white px-8 py-6">
                <h2 className="text-3xl tracking-tight">{name}</h2>
                <p className="mt-1 text-sm text-neutral-200">{contact}</p>
              </header>
              <div className="h-1 bg-black" />
              <div className="px-8 py-8">
                <p className="text-sm">{review.job.company} · {review.job.title}</p>
                <p className="mt-6 text-sm leading-6">Dear {review.job.company} hiring team,</p>
                <p className="mt-4 text-sm leading-6 whitespace-pre-wrap">{coverLetter}</p>
                <p className="mt-6 text-sm leading-6">
                  Sincerely,
                  <br />
                  {name}
                </p>
              </div>
            </article>
          )}
        </div>
      )}
    </Shell>
  );
}
