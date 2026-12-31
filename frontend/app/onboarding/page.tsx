"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Question = { id: string; prompt: string } | null;
type Occupation = { code: string; title: string; job_zone: number | null; alternate_titles: string[] };

export default function OnboardingPage() {
  const router = useRouter();
  const [step, setStep] = useState(1);
  const [question, setQuestion] = useState<Question>(null);
  const [answer, setAnswer] = useState("");
  const [resume, setResume] = useState<Record<string, unknown> | null>(null);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<Occupation[]>([]);
  const [picked, setPicked] = useState<Occupation[]>([]);
  const [suggestions, setSuggestions] = useState<{ title: string; reason: string; job_types: string[] }[]>([]);
  const [error, setError] = useState("");
  const [terms, setTerms] = useState<{ enabled: boolean; summary: string; accepted: boolean } | null>(null);
  const [acceptedTerms, setAcceptedTerms] = useState(false);

  async function loadInterview() {
    const data = await api<{ question: Question; complete: boolean }>("/api/onboarding/interview");
    setQuestion(data.question);
    if (data.complete) setStep(2);
  }

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch
    loadInterview().catch((err) => setError(err instanceof Error ? err.message : "Could not load interview"));
    api<{ enabled: boolean; summary: string; accepted: boolean }>("/api/billing/terms")
      .then((data) => {
        setTerms(data);
        setAcceptedTerms(data.accepted);
      })
      .catch(() => setTerms(null));
  }, []);

  async function submitAnswer(e: FormEvent) {
    e.preventDefault();
    if (!question) return;
    const data = await api<{ question: Question; complete: boolean }>("/api/onboarding/interview", {
      method: "POST",
      body: JSON.stringify({ question_id: question.id, answer }),
    });
    setAnswer("");
    setQuestion(data.question);
    if (data.complete) {
      try {
        const built = await api<Record<string, unknown>>("/api/onboarding/interview/build", { method: "POST" });
        setResume(built);
        const suggested = await api<{ suggestions: { title: string; reason: string; job_types: string[] }[] }>("/api/onboarding/suggestions");
        setSuggestions(suggested.suggestions);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Resume draft could not be built. You can still finish onboarding.");
      }
      setStep(2);
    }
  }

  async function search(e: FormEvent) {
    e.preventDefault();
    const data = await api<{ results: Occupation[] }>(`/api/taxonomy/search?q=${encodeURIComponent(query)}`);
    setHits(data.results);
  }

  async function saveTargets() {
    await api("/api/onboarding/targets", {
      method: "POST",
      body: JSON.stringify({ codes: picked.map((p) => p.code), titles: picked.map((p) => p.title), job_types: ["full-time", "part-time"] }),
    });
    setStep(3);
  }

  async function finish(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    await api("/api/preferences", {
      method: "PUT",
      body: JSON.stringify({
        target_titles: picked.map((p) => p.title),
        remote_only: form.get("remote_only") === "on",
        locations: String(form.get("location") || "")
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
        min_salary: Number(form.get("min_salary") || 0),
        company_blacklist: [],
        match_threshold: 85,
        daily_apply_cap: Number(form.get("cap") || 10),
        greenhouse_boards: [],
        lever_companies: [],
        ashby_boards: [],
        auto_apply: false,
        review_mode: "auto",
        auto_submit_threshold: 85,
        review_floor: 70,
      }),
    });
    if (terms?.enabled && !terms.accepted) {
      if (!acceptedTerms) {
        setError("Accept the billing terms before finishing onboarding.");
        return;
      }
      await api("/api/billing/terms/accept", { method: "POST" });
    }
    await api("/api/onboarding/complete", { method: "POST" });
    try {
      await api("/api/jobs/discover", { method: "POST" });
    } catch {
      // Discovery can wait. Completion is already saved, so the tracker stays reachable.
    }
    router.push("/tracker");
  }

  return (
    <Shell>
      <p className="text-mute text-sm">Onboarding</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">
        {step === 1 ? "Resume interview" : step === 2 ? "Career targeting" : "Preferences"}
      </h1>
      {error && <p className="mt-4">{error}</p>}
      {step === 1 && question && (
        <form onSubmit={submitAnswer} className="panel mt-8 p-6 space-y-4">
          <p className="text-lg">{question.prompt}</p>
          <textarea className="w-full px-3 py-2 h-28" value={answer} onChange={(e) => setAnswer(e.target.value)} required />
          <button className="rounded-full bg-ink text-bg px-5 py-2">Save answer</button>
          <label className="block text-sm text-mute">
            Optional resume upload (PDF or DOCX)
            <input
              type="file"
              accept=".pdf,.docx"
              className="mt-2 block"
              onChange={async (e) => {
                const file = e.target.files?.[0];
                if (!file) return;
                const body = new FormData();
                body.append("file", file);
                const csrf = document.cookie.split("; ").find((row) => row.startsWith("rs_csrf="))?.split("=")[1] || "";
                const res = await fetch("/api/onboarding/resume-upload", {
                  method: "POST",
                  body,
                  credentials: "include",
                  headers: { "X-CSRF-Token": decodeURIComponent(csrf) },
                });
                if (!res.ok) setError("Resume upload was rejected");
              }}
            />
          </label>
          <button
            type="button"
            className="text-sm underline"
            onClick={async () => {
              await api("/api/onboarding/skip", { method: "POST" });
              router.push("/tracker");
            }}
          >
            Skip for now
          </button>
        </form>
      )}
      {step === 2 && (
        <div className="mt-8 space-y-6">
          {suggestions.length > 0 && (
            <section className="panel p-6 space-y-2">
              <h2 className="font-display text-2xl">Suggested targets</h2>
              {suggestions.map((item) => (
                <p key={item.title} className="text-sm">
                  {item.title}: <span className="text-mute">{item.reason}</span>
                </p>
              ))}
            </section>
          )}
          {resume && (
            <section className="panel p-6">
              <h2 className="font-display text-2xl">Draft resume</h2>
              <p className="text-mute mt-2">Review this in the resume builder. Nothing was invented beyond your answers.</p>
              <p className="mt-3">{String(resume.headline || "")}</p>
              {Array.isArray(resume.fabrication_flags) && resume.fabrication_flags.length > 0 && (
                <p className="mt-2">Flagged: {(resume.fabrication_flags as string[]).join("; ")}</p>
              )}
            </section>
          )}
          <form onSubmit={search} className="panel p-6 flex gap-3">
            <input className="flex-1 px-3 py-2" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search occupations, including cashier or physician" />
            <button className="rounded-full bg-ink text-bg px-4 py-2">Search</button>
          </form>
          <div className="grid gap-2">
            {hits.map((hit) => (
              <button
                key={hit.code}
                type="button"
                className="panel p-3 text-left"
                onClick={() => setPicked((cur) => (cur.some((p) => p.code === hit.code) ? cur : [...cur, hit]))}
              >
                {hit.title}
                <span className="text-mute text-sm"> · job zone {hit.job_zone ?? "n/a"}</span>
              </button>
            ))}
          </div>
          <div className="flex flex-wrap gap-2">
            {picked.map((p) => (
              <button key={p.code} type="button" className="rounded-full border border-raised px-3 py-1 text-sm" onClick={() => setPicked((cur) => cur.filter((x) => x.code !== p.code))}>
                {p.title} ×
              </button>
            ))}
          </div>
          <button type="button" onClick={saveTargets} className="rounded-full bg-ink text-bg px-5 py-2">
            Save targets
          </button>
        </div>
      )}
      {step === 3 && (
        <form onSubmit={finish} className="panel mt-8 p-6 grid grid-cols-2 gap-4">
          <input name="location" placeholder="Location or remote" className="px-3 py-2 col-span-2" />
          <input name="min_salary" type="number" placeholder="Minimum pay" className="px-3 py-2" />
          <input name="cap" type="number" defaultValue={10} className="px-3 py-2" />
          <label className="col-span-2 text-sm text-mute flex items-center gap-2">
            <input name="remote_only" type="checkbox" /> Remote only
          </label>
          <p className="col-span-2 text-sm text-mute">Auto-approve stays on by default. Integrations can be connected later.</p>
          {terms?.enabled && (
            <label className="col-span-2 text-sm text-mute flex items-start gap-2">
              <input type="checkbox" checked={acceptedTerms} onChange={(e) => setAcceptedTerms(e.target.checked)} />
              <span>{terms.summary}</span>
            </label>
          )}
          <button className="col-span-2 rounded-full bg-ink text-bg py-2">Finish and discover jobs</button>
        </form>
      )}
    </Shell>
  );
}
