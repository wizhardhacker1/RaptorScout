"use client";

import { FormEvent, useEffect, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

type Resume = {
  headline: string;
  summary_html: string;
  location: string;
  email: string;
  phone: string;
  website: string;
  experience: { title: string; company: string; dates: string; bullets: string[] }[];
  education: { school: string; degree: string; dates: string }[];
  skills: string[];
  metrics: string[];
  behavioral_qa: { q: string; a: string }[];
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
  behavioral_qa: [{ q: "", a: "" }],
};

export default function ResumePage() {
  const [resume, setResume] = useState<Resume>(empty);
  const [status, setStatus] = useState("");

  useEffect(() => {
    api<Resume>("/api/resume").then(setResume).catch(() => setResume(empty));
  }, []);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    await api("/api/resume", { method: "PUT", body: JSON.stringify(resume) });
    setStatus("Saved");
  }

  return (
    <Shell>
      <p className="text-mute text-sm tracking-[0.2em] uppercase">Master resume</p>
      <h1 className="text-4xl mt-2">Resume builder</h1>
      <form onSubmit={onSubmit} className="mt-8 space-y-6">
        <section className="bg-surface/80 border border-raised p-6 grid grid-cols-2 gap-4">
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
        <section className="bg-surface/80 border border-raised p-6 space-y-3">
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
        <section className="bg-surface/80 border border-raised p-6 space-y-3">
          <h2 className="text-xl">Education</h2>
          {resume.education.map((item, idx) => (
            <div key={idx} className="grid grid-cols-3 gap-3">
              <input className="px-3 py-2" value={item.school} placeholder="School" onChange={(e) => {
                const education = [...resume.education];
                education[idx] = { ...item, school: e.target.value };
                setResume({ ...resume, education });
              }} />
              <input className="px-3 py-2" value={item.degree} placeholder="Degree" onChange={(e) => {
                const education = [...resume.education];
                education[idx] = { ...item, degree: e.target.value };
                setResume({ ...resume, education });
              }} />
              <input className="px-3 py-2" value={item.dates} placeholder="Dates" onChange={(e) => {
                const education = [...resume.education];
                education[idx] = { ...item, dates: e.target.value };
                setResume({ ...resume, education });
              }} />
            </div>
          ))}
        </section>
        <section className="bg-surface/80 border border-raised p-6 grid grid-cols-2 gap-4">
          <label className="text-sm text-mute">
            Skills
            <textarea className="mt-1 w-full px-3 py-2 h-28" value={resume.skills.join(", ")} onChange={(e) => setResume({ ...resume, skills: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })} />
          </label>
          <label className="text-sm text-mute">
            Metrics
            <textarea className="mt-1 w-full px-3 py-2 h-28" value={resume.metrics.join("\n")} onChange={(e) => setResume({ ...resume, metrics: e.target.value.split("\n") })} />
          </label>
        </section>
        <section className="bg-surface/80 border border-raised p-6 space-y-3">
          <h2 className="text-xl">Behavioral Q&A bank</h2>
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
        <button className="bg-ink text-bg px-5 py-2">Save resume</button>
        {status && <span className="ml-3 text-sm text-mute">{status}</span>}
      </form>
    </Shell>
  );
}
