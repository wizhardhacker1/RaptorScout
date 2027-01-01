"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";
import { DEGREE_OPTIONS } from "@/lib/degrees";

type Occupation = { code: string; title: string; job_zone: number | null; alternate_titles: string[] };

export default function OnboardingPage() {
  const router = useRouter();
  const [step, setStep] = useState(1);
  const [resume, setResume] = useState<Record<string, unknown> | null>(null);
  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<Occupation[]>([]);
  const [picked, setPicked] = useState<Occupation[]>([]);
  const [suggestions, setSuggestions] = useState<{ title: string; reason: string; job_types: string[] }[]>([]);

  const [error, setError] = useState("");
  const [terms, setTerms] = useState<{ enabled: boolean; summary: string; accepted: boolean } | null>(null);
  const [acceptedTerms, setAcceptedTerms] = useState(false);
  const [fields, setFields] = useState<string[]>(["Software"]);
  const [profileNote, setProfileNote] = useState("");
  const [profileSuggestions, setProfileSuggestions] = useState<{ profile: string; reason: string; source: string }[]>([]);
  const [catalog, setCatalog] = useState<string[]>(["Software", "Healthcare", "Operations", "Education", "Trades"]);
  const [experience, setExperience] = useState("experienced");
  const [education, setEducation] = useState("Bachelor's degree");
  const [workType, setWorkType] = useState("full-time");
  const [radius, setRadius] = useState("25");
  const [salaryBand, setSalaryBand] = useState("60000-90000");
  const [availability, setAvailability] = useState("immediate");
  const [locationChoice, setLocationChoice] = useState("");
  const [workSettings, setWorkSettings] = useState<string[]>(["remote"]);
  const [relocate, setRelocate] = useState(false);
  const [relocateTo, setRelocateTo] = useState("");
  const [timezone, setTimezone] = useState("");
  const [notes, setNotes] = useState("");
  const [under18, setUnder18] = useState(false);
  const [draft, setDraft] = useState<{ headline: string; summary: string; excerpt: string; skills?: string[]; education?: { degree: string }[] } | null>(null);

  useEffect(() => {
    api<{ enabled: boolean; summary: string; accepted: boolean }>("/api/billing/terms")
      .then((data) => {
        setTerms(data);
        setAcceptedTerms(data.accepted);
      })
      .catch(() => setTerms(null));
    api<{ suggestions: { profile: string; reason: string; source: string }[]; note: string; catalog: string[] }>("/api/onboarding/profile-suggestions")
      .then((data) => {
        setProfileSuggestions(data.suggestions || []);
        setProfileNote(data.note || "");
        if (data.catalog?.length) setCatalog(data.catalog);
        const suggested = (data.suggestions || []).map((item) => item.profile);
        if (suggested.length) setFields(suggested);
      })
      .catch(() => undefined);
    api<{ location: string }>("/api/resume")
      .then((resume) => {
        if (resume.location) setLocationChoice(resume.location);
      })
      .catch(() => undefined);
  }, []);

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
    sessionStorage.setItem("rs_discover", "1");
    router.push("/tracker");
  }

  return (
    <Shell>
      <p className="text-mute text-sm">Onboarding</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">
        {step === 1 ? "Profile" : step === 2 ? "Career targeting" : "Preferences"}
      </h1>
      {error && <p className="mt-4">{error}</p>}
      {step === 1 && (
        <div className="panel mt-8 p-6 space-y-4">
          <p className="text-sm">Onboarding uses the same My Profile sections. Upload a resume, then finish the remaining sections there. Nothing entered later replaces a field you already saved.</p>
          <a className="underline text-sm" href="/profile">Continue in My Profile</a>
          <label className="block text-sm text-mute">
            Upload resume (PDF or DOCX)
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
                if (!res.ok) {
                  const body = await res.json().catch(() => ({}));
                  setError(typeof body.detail === "string" ? body.detail : "Resume upload was rejected");
                  return;
                }
                setError("");
                const data = await res.json();
                setDraft(data.draft);
                if (data.needs_choice) setError("Resume builder already has edits. Open Resume to merge or replace.");
              }}
            />
          </label>
          {draft && (
            <div className="space-y-2">
              <p className="text-sm">Confirm the draft profile. Nothing was added beyond the resume text.</p>
              <p>{draft.headline}</p>
              <p className="text-sm text-mute">{draft.summary}</p>
              {draft.skills && draft.skills.length > 0 && <p className="text-sm">Skills: {draft.skills.join(", ")}</p>}
              {draft.education?.[0]?.degree && <p className="text-sm">Education: {draft.education[0].degree}</p>}
              <button
                type="button"
                className="rounded-full bg-ink text-bg px-4 py-2 text-sm"
                onClick={async () => {
                  await api("/api/onboarding/resume-confirm", {
                    method: "POST",
                    body: JSON.stringify({
                      headline: draft.headline,
                      summary: draft.summary,
                      skills: draft.skills || [],
                      education: draft.education || [],
                      location: locationChoice,
                    }),
                  });
                  setStep(2);
                }}
              >
                Confirm draft
              </button>
            </div>
          )}
          <p className="text-sm text-mute">Choose one or more career profiles</p>
          {profileNote && <p className="text-sm">{profileNote}</p>}
          {profileSuggestions.map((item) => (
            <p key={item.profile} className="text-sm text-mute">
              {item.source === "ai" ? "Suggested by AI: " : "Suggested: "}
              {item.profile}. {item.reason}
            </p>
          ))}
          <div className="flex flex-wrap gap-2">
            {["high_school", "college", "entry_level", "experienced", "career_changer", "executive"].map((item) => (
              <button key={item} type="button" className={`rounded-full border px-3 py-1 text-sm ${experience === item ? "bg-ink text-bg" : ""}`} onClick={() => setExperience(item)}>
                {item.replace("_", " ")}
              </button>
            ))}
          </div>
          <div className="flex flex-wrap gap-2">
            {catalog.map((item) => (
              <button
                key={item}
                type="button"
                className={`rounded-full border px-3 py-1 text-sm ${fields.includes(item) ? "bg-ink text-bg" : ""}`}
                onClick={() => setFields((current) => (current.includes(item) ? current.filter((value) => value !== item) : [...current, item]))}
              >
                {item}
              </button>
            ))}
          </div>
          <label className="block text-sm text-mute">
            Highest education
            <select className="mt-1 block w-full px-3 py-2" value={education} onChange={(e) => setEducation(e.target.value)}>
              {DEGREE_OPTIONS.map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </label>
          <select className="px-3 py-2" value={workType} onChange={(e) => setWorkType(e.target.value)}>
            <option value="full-time">Full-time</option>
            <option value="part-time">Part-time</option>
            <option value="contract">Contract</option>
            <option value="internship">Internship</option>
          </select>
          <label className="block text-sm text-mute col-span-2">
            Location
            <input className="mt-1 px-3 py-2 w-full" placeholder="ZIP, city, or address" value={locationChoice} onChange={(e) => setLocationChoice(e.target.value)} />
            <span className="mt-1 block text-xs">ZIP, city, or address; used only to find jobs near you. Street address is not stored.</span>
          </label>
          <div className="flex flex-wrap gap-2">
            {["remote", "hybrid", "on-site"].map((item) => (
              <button key={item} type="button" className={`rounded-full border px-3 py-1 text-sm ${workSettings.includes(item) ? "bg-ink text-bg" : ""}`} onClick={() => setWorkSettings((current) => (current.includes(item) ? current.filter((value) => value !== item) : [...current, item]))}>
                {item}
              </button>
            ))}
          </div>
          <label className="block text-sm text-mute">
            Commute radius: {radius} miles
            <input className="mt-1 w-full" type="range" min={0} max={100} value={radius} onChange={(e) => setRadius(e.target.value)} />
          </label>
          <label className="text-sm text-mute flex items-center gap-2">
            <input type="checkbox" checked={relocate} onChange={(e) => setRelocate(e.target.checked)} /> Willing to relocate
          </label>
          {relocate && <input className="px-3 py-2 w-full" placeholder="Relocate to city, state, or ZIP" value={relocateTo} onChange={(e) => setRelocateTo(e.target.value)} />}
          <input className="px-3 py-2 w-full" placeholder="Time zone for remote roles" value={timezone} onChange={(e) => setTimezone(e.target.value)} />
          <select className="px-3 py-2" value={salaryBand} onChange={(e) => setSalaryBand(e.target.value)}>
            <option value="0-40000">Under 40k</option>
            <option value="40000-60000">40k-60k</option>
            <option value="60000-90000">60k-90k</option>
            <option value="90000+">90k+</option>
          </select>
          <select className="px-3 py-2" value={availability} onChange={(e) => setAvailability(e.target.value)}>
            <option value="immediate">Available now</option>
            <option value="two_weeks">Two weeks</option>
            <option value="flexible">Flexible</option>
          </select>
          {experience === "high_school" && (
            <label className="text-sm text-mute flex items-center gap-2">
              <input type="checkbox" checked={under18} onChange={(e) => setUnder18(e.target.checked)} /> I am under 18
            </label>
          )}
          <textarea className="w-full px-3 py-2 h-20" placeholder="Optional notes" value={notes} onChange={(e) => setNotes(e.target.value)} />
          <button
            type="button"
            className="rounded-full bg-ink text-bg px-5 py-2"
            onClick={async () => {
              const built = await api<{ resume: Record<string, unknown> }>("/api/onboarding/profile", {
                method: "POST",
                body: JSON.stringify({
                  fields,
                  experience_level: experience,
                  education,
                  work_type: workType,
                  location: locationChoice,
                  work_settings: workSettings,
                  willing_to_relocate: relocate,
                  relocate_to: relocateTo,
                  timezone,
                  radius_miles: Number(radius),
                  salary_band: salaryBand,
                  availability,
                  under_18: under18,
                  notes,
                }),
              });
              setResume(built.resume);
              const suggested = await api<{ suggestions: { title: string; reason: string; job_types: string[] }[] }>("/api/onboarding/suggestions");
              setSuggestions(suggested.suggestions);
              setStep(2);
            }}
          >
            Save profile
          </button>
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
        </div>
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
