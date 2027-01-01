"use client";

import { FormEvent, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";
import { DEGREE_OPTIONS } from "@/lib/degrees";

type Resume = {
  headline: string;
  summary_html: string;
  location: string;
  email: string;
  phone: string;
  website: string;
  experience: { title: string; company: string; location?: string; dates: string; bullets: string[] }[];
  education: { school: string; degree: string; dates: string }[];
  skills: string[];
  metrics: string[];
  certifications: string[];
  projects: { name: string; bullets: string[] }[];
  suggested_skills?: string[];
  ai_note?: string;
  behavioral_qa: { q: string; a: string }[];
  behavioral_profile?: { summary?: string; strengths?: string[] };
  pending_upload?: boolean;
};

const empty: Resume = {
  headline: "",
  summary_html: "",
  location: "",
  email: "",
  phone: "",
  website: "",
  experience: [{ title: "", company: "", dates: "", bullets: [""] }],
  education: [{ school: "", degree: "", dates: "" }],
  skills: [],
  metrics: [""],
  certifications: [],
  projects: [],
  suggested_skills: [],
  behavioral_qa: [{ q: "", a: "" }],
};

export default function ResumePage() {
  const [resume, setResume] = useState<Resume>(empty);
  const [status, setStatus] = useState("");
  const [versions, setVersions] = useState<{ id: string; version_number: number; change_note: string; archived: boolean }[]>([]);
  const [diff, setDiff] = useState("");
  const [improve, setImprove] = useState<{ message?: string; critique?: string; proposals?: { section: string; original: string; proposed: string; flag: string }[] } | null>(null);
  const [bank, setBank] = useState<{ likert?: { id: string; text: string }[]; sjt?: { id: string; prompt: string; choices: { id: string; text: string }[] }[]; note?: string }>({});
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [followUp, setFollowUp] = useState("");

  async function loadVersions() {
    setVersions(await api("/api/resume/versions"));
  }

  useEffect(() => {
    api<Resume>("/api/resume").then(setResume).catch(() => setResume(empty));
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial fetch
    loadVersions().catch(() => setVersions([]));
    api<{ likert?: { id: string; text: string }[]; sjt?: { id: string; prompt: string; choices: { id: string; text: string }[] }[]; note?: string }>("/api/resume/behavioral-bank").then(setBank).catch(() => setBank({}));
  }, []);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    await api("/api/resume", { method: "PUT", body: JSON.stringify({ ...resume, suggested_skills: resume.suggested_skills || [], change_note: "Edited in resume builder" }) });
    setStatus("Saved");
    await loadVersions();
  }

  return (
    <Shell>
      <p className="text-mute text-sm">Master resume</p>
      <h1 className="font-display text-4xl mt-2 tracking-tight">Resume builder</h1>
      <section className="panel mt-6 p-4 space-y-3">
        <label className="block text-sm text-mute">
          Upload a resume to fill the builder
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
                setStatus("Resume upload was rejected");
                return;
              }
              const data = await res.json();
              if (data.needs_choice) setStatus("This builder already has edits. Choose merge or replace.");
              else {
                setResume(await api<Resume>("/api/resume"));
                setStatus(data.draft?.ai_note || "Builder filled from the uploaded resume.");
              }
            }}
          />
        </label>
        {resume.pending_upload && (
          <div className="flex gap-3 text-sm">
            <button type="button" className="underline" onClick={async () => { setResume(await api<Resume>("/api/resume/upload-choice", { method: "POST", body: JSON.stringify({ mode: "merge" }) })); setStatus("Merged upload into the builder."); }}>Merge upload</button>
            <button type="button" className="underline" onClick={async () => { setResume(await api<Resume>("/api/resume/upload-choice", { method: "POST", body: JSON.stringify({ mode: "replace" }) })); setStatus("Replaced builder fields from the upload."); }}>Replace with upload</button>
          </div>
        )}
        <button
          type="button"
          className="rounded-full border border-raised px-4 py-2 text-sm"
          onClick={async () => {
            try {
              setImprove(await api("/api/resume/improve", { method: "POST" }));
            } catch (err) {
              setImprove({ message: err instanceof Error ? err.message : "Could not improve the resume" });
            }
          }}
        >
          Improve with AI
        </button>
        {resume.ai_note && <p className="text-sm">{resume.ai_note}</p>}
        {improve?.message && <p className="text-sm">{improve.message}</p>}
        {improve?.critique && <p className="text-sm">{improve.critique}</p>}
        {(improve?.proposals || []).map((proposal) => (
          <div key={proposal.original} className="text-sm border-t border-raised pt-2">
            <p>{proposal.original}</p>
            {proposal.proposed !== proposal.original && <p>{proposal.proposed}</p>}
            {proposal.flag && <p className="text-mute">Suggestion: {proposal.flag}</p>}
            <button
              type="button"
              className="underline"
              onClick={async () => {
                setResume(await api<Resume>("/api/resume/improve/apply", { method: "POST", body: JSON.stringify({ accepted: [proposal] }) }));
                setStatus("Accepted suggestion.");
              }}
            >
              Accept
            </button>
          </div>
        ))}
      </section>
      <form onSubmit={onSubmit} className="mt-8 space-y-6">
        <section className="panel p-6 grid grid-cols-2 gap-4">
          <input className="px-3 py-2 col-span-2" value={resume.headline} onChange={(e) => setResume({ ...resume, headline: e.target.value })} placeholder="Headline" />
          <input className="px-3 py-2" value={resume.email} onChange={(e) => setResume({ ...resume, email: e.target.value })} placeholder="Email" />
          <input className="px-3 py-2" value={resume.phone} onChange={(e) => setResume({ ...resume, phone: e.target.value })} placeholder="Phone" />
          <input className="px-3 py-2" value={resume.location} onChange={(e) => setResume({ ...resume, location: e.target.value })} placeholder="Location" />
          <input className="px-3 py-2" value={resume.website} onChange={(e) => setResume({ ...resume, website: e.target.value })} placeholder="Website" />
          <label className="col-span-2 text-sm text-mute">
            Summary (rich text)
            <div
              className="mt-1 min-h-28 border border-raised bg-bg px-3 py-2 text-ink"
              contentEditable
              suppressContentEditableWarning
              dangerouslySetInnerHTML={{ __html: resume.summary_html }}
              onBlur={(e) => setResume({ ...resume, summary_html: e.currentTarget.innerHTML })}
            />
          </label>
        </section>
        <section className="panel p-6 space-y-3">
          <h2 className="text-xl">Experience</h2>
          {resume.experience.map((item, idx) => (
            <div key={idx} className="grid grid-cols-3 gap-3">
              <input className="px-3 py-2" value={item.title} placeholder="Title" onChange={(e) => {
                const experience = [...resume.experience];
                experience[idx] = { ...item, title: e.target.value };
                setResume({ ...resume, experience });
              }} />
              <input className="px-3 py-2" value={item.company} placeholder="Company" onChange={(e) => {
                const experience = [...resume.experience];
                experience[idx] = { ...item, company: e.target.value };
                setResume({ ...resume, experience });
              }} />
              <input className="px-3 py-2" value={item.dates} placeholder="Dates" onChange={(e) => {
                const experience = [...resume.experience];
                experience[idx] = { ...item, dates: e.target.value };
                setResume({ ...resume, experience });
              }} />
              <input className="px-3 py-2" value={item.location || ""} placeholder="Location" onChange={(e) => {
                const experience = [...resume.experience];
                experience[idx] = { ...item, location: e.target.value };
                setResume({ ...resume, experience });
              }} />
              <textarea className="px-3 py-2 col-span-3" value={(item.bullets || []).join("\n")} onChange={(e) => {
                const experience = [...resume.experience];
                experience[idx] = { ...item, bullets: e.target.value.split("\n") };
                setResume({ ...resume, experience });
              }} />
            </div>
          ))}
          <button type="button" className="text-sm underline" onClick={() => setResume({ ...resume, experience: [...resume.experience, { title: "", company: "", dates: "", bullets: [""] }] })}>
            Add role
          </button>
        </section>
        <section className="panel p-6 space-y-3">
          <h2 className="text-xl">Education</h2>
          {resume.education.map((item, idx) => (
            <div key={idx} className="grid grid-cols-3 gap-3">
              <input className="px-3 py-2" value={item.school} placeholder="School" onChange={(e) => {
                const education = [...resume.education];
                education[idx] = { ...item, school: e.target.value };
                setResume({ ...resume, education });
              }} />
              <select className="px-3 py-2" value={item.degree} onChange={(e) => {
                const education = [...resume.education];
                education[idx] = { ...item, degree: e.target.value };
                setResume({ ...resume, education });
              }}>
                <option value="">Degree</option>
                {DEGREE_OPTIONS.map((degree) => (
                  <option key={degree}>{degree}</option>
                ))}
                {item.degree && !DEGREE_OPTIONS.includes(item.degree) && <option>{item.degree}</option>}
              </select>
              <input className="px-3 py-2" value={item.dates} placeholder="Dates" onChange={(e) => {
                const education = [...resume.education];
                education[idx] = { ...item, dates: e.target.value };
                setResume({ ...resume, education });
              }} />
            </div>
          ))}
        </section>
        <section className="panel p-6 grid grid-cols-2 gap-4">
          <label className="text-sm text-mute">
            Skills
            <textarea className="mt-1 w-full px-3 py-2 h-28" value={resume.skills.join(", ")} onChange={(e) => setResume({ ...resume, skills: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} />
            {(resume.suggested_skills || []).length > 0 && (
              <div className="mt-3 space-y-2">
                <p>Suggested from experience. Accept a skill to add it.</p>
                <div className="flex flex-wrap gap-2">
                  {(resume.suggested_skills || []).map((skill) => (
                    <button
                      key={skill}
                      type="button"
                      className="rounded-full border border-raised px-3 py-1 text-sm"
                      onClick={() => setResume({
                        ...resume,
                        skills: resume.skills.includes(skill) ? resume.skills : [...resume.skills, skill],
                        suggested_skills: (resume.suggested_skills || []).filter((item) => item !== skill),
                      })}
                    >
                      Accept {skill}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </label>
          <label className="text-sm text-mute">
            Metrics
            <textarea className="mt-1 w-full px-3 py-2 h-28" value={resume.metrics.join("\n")} onChange={(e) => setResume({ ...resume, metrics: e.target.value.split("\n") })} />
          </label>
          <label className="text-sm text-mute col-span-2">
            Projects
            <textarea className="mt-1 w-full px-3 py-2 h-20" value={(resume.projects || []).map((item) => [item.name, ...(item.bullets || [])].join(" | ")).join("\n")} onChange={(e) => setResume({ ...resume, projects: e.target.value.split("\n").filter(Boolean).map((line) => { const [name, ...bullets] = line.split("|").map((part) => part.trim()); return { name: name || "", bullets }; }) })} />
          </label>
          <label className="text-sm text-mute col-span-2">
            Certifications
            <textarea className="mt-1 w-full px-3 py-2 h-20" value={(resume.certifications || []).join("\n")} onChange={(e) => setResume({ ...resume, certifications: e.target.value.split("\n").map((s) => s.trim()).filter(Boolean) })} />
          </label>
        </section>
        <section className="panel p-6 space-y-3">
          <h2 className="text-xl">Behavioral assessment</h2>
          <p className="text-sm text-mute">{bank.note || "Optional. Results are work strengths, not a clinical diagnosis."}</p>
          {(bank.likert || []).map((item) => (
            <label key={item.id} className="block text-sm">
              {item.text}
              <select className="mt-1 block px-3 py-2" value={answers[item.id] || ""} onChange={(e) => setAnswers({ ...answers, [item.id]: e.target.value })}>
                <option value="">Skip</option>
                <option value="1">Strongly disagree</option>
                <option value="2">Disagree</option>
                <option value="3">Neutral</option>
                <option value="4">Agree</option>
                <option value="5">Strongly agree</option>
              </select>
            </label>
          ))}
          {(bank.sjt || []).map((item) => (
            <label key={item.id} className="block text-sm">
              {item.prompt}
              <select className="mt-1 block w-full px-3 py-2" value={answers[item.id] || ""} onChange={(e) => setAnswers({ ...answers, [item.id]: e.target.value })}>
                <option value="">Skip</option>
                {item.choices.map((choice) => <option key={choice.id} value={choice.id}>{choice.text}</option>)}
              </select>
            </label>
          ))}
          <label className="block text-sm text-mute">
            Optional follow-up
            <textarea className="mt-1 w-full px-3 py-2 h-20" value={followUp} onChange={(e) => setFollowUp(e.target.value)} />
          </label>
          <button
            type="button"
            className="rounded-full border border-raised px-4 py-2 text-sm"
            onClick={async () => {
              const scored = await api<{ summary: string }>("/api/resume/behavioral-assessment", { method: "POST", body: JSON.stringify({ answers, follow_up: followUp }) });
              setResume({ ...resume, behavioral_profile: scored });
              setStatus(scored.summary);
            }}
          >
            Score assessment
          </button>
          {resume.behavioral_profile?.summary && <p className="text-sm">{resume.behavioral_profile.summary}</p>}
          {resume.behavioral_qa.map((item, idx) => (
            <div key={idx} className="space-y-2">
              <input className="w-full px-3 py-2" value={item.q} placeholder="Question" onChange={(e) => {
                const behavioral_qa = [...resume.behavioral_qa];
                behavioral_qa[idx] = { ...item, q: e.target.value };
                setResume({ ...resume, behavioral_qa });
              }} />
              <textarea className="w-full px-3 py-2" value={item.a} placeholder="Answer" onChange={(e) => {
                const behavioral_qa = [...resume.behavioral_qa];
                behavioral_qa[idx] = { ...item, a: e.target.value };
                setResume({ ...resume, behavioral_qa });
              }} />
            </div>
          ))}
        </section>
        <button className="rounded-full bg-ink text-bg px-5 py-2">Save resume</button>
        {status && <span className="ml-3 text-sm text-mute">{status}</span>}
      </form>
      <section className="panel mt-8 p-6 space-y-3">
        <h2 className="font-display text-2xl">Versions</h2>
        {versions.map((version) => (
          <div key={version.id} className="flex flex-wrap items-center gap-3 text-sm">
            <span>v{version.version_number}</span>
            <span className="text-mute">{version.change_note}</span>
            {version.archived && <span className="text-mute">archived</span>}
            <button type="button" className="underline" onClick={async () => {
              const data = await api<{ changes: { field: string }[] }>(`/api/resume/versions/${version.id}/diff`);
              setDiff(data.changes.map((c) => c.field).join(", ") || "No field changes");
            }}>Diff</button>
            <button type="button" className="underline" onClick={async () => {
              await api(`/api/resume/versions/${version.id}/restore`, { method: "POST" });
              setResume(await api<Resume>("/api/resume"));
              await loadVersions();
            }}>Restore</button>
          </div>
        ))}
        {diff && <p className="text-sm text-mute">Changed fields: {diff}</p>}
      </section>
    </Shell>
  );
}
