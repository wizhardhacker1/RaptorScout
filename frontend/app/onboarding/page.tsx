"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";
import { Shell } from "@/components/Shell";
import { api } from "@/lib/api";

export default function OnboardingPage() {
  const router = useRouter();
  const [step, setStep] = useState(1);
  const [error, setError] = useState("");

  async function saveResume(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const skills = String(form.get("skills") || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    try {
      await api("/api/resume", {
        method: "PUT",
        body: JSON.stringify({
          headline: form.get("headline"),
          summary_html: `<p>${form.get("summary")}</p>`,
          location: form.get("location"),
          email: form.get("email"),
          phone: form.get("phone"),
          website: "",
          experience: [
            {
              title: form.get("role"),
              company: form.get("company"),
              dates: form.get("dates"),
              bullets: [String(form.get("bullet") || "")],
            },
          ],
          education: [{ school: form.get("school"), degree: form.get("degree"), dates: "" }],
          skills,
          metrics: [String(form.get("metric") || "")],
          behavioral_qa: [{ q: "Tell me about yourself", a: String(form.get("summary") || "") }],
        }),
      });
      setStep(2);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save resume");
    }
  }

  async function savePrefs(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    try {
      await api("/api/preferences", {
        method: "PUT",
        body: JSON.stringify({
          target_titles: String(form.get("titles") || "")
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          remote_only: form.get("remote_only") === "on",
          locations: [],
          min_salary: Number(form.get("min_salary") || 0),
          company_blacklist: String(form.get("blacklist") || "")
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          match_threshold: Number(form.get("threshold") || 85),
          daily_apply_cap: Number(form.get("cap") || 10),
          greenhouse_boards: [],
          lever_companies: [],
          ashby_boards: [],
          auto_apply: false,
          review_queue_enabled: true,
        }),
      });
      await api("/api/onboarding/complete", { method: "POST" });
      router.push("/tracker");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save preferences");
    }
  }

  return (
    <Shell>
      <p className="text-mute text-sm tracking-[0.2em] uppercase">Onboarding</p>
      <h1 className="text-4xl mt-2">Build the flight plan</h1>
      <p className="text-mute mt-3 max-w-2xl">Master resume first, then targeting rules. Auto-apply stays off until you enable it after MFA.</p>
      {error && <p className="mt-4">{error}</p>}
      {step === 1 ? (
        <form onSubmit={saveResume} className="mt-8 grid grid-cols-2 gap-4 bg-surface/80 border border-raised p-6">
          <input name="headline" placeholder="Headline" required className="px-3 py-2 col-span-2" />
          <input name="email" placeholder="Email" className="px-3 py-2" />
          <input name="phone" placeholder="Phone" className="px-3 py-2" />
          <input name="location" placeholder="Location" className="px-3 py-2" />
          <input name="role" placeholder="Current title" className="px-3 py-2" />
          <input name="company" placeholder="Company" className="px-3 py-2" />
          <input name="dates" placeholder="Dates" className="px-3 py-2" />
          <input name="school" placeholder="School" className="px-3 py-2" />
          <input name="degree" placeholder="Degree" className="px-3 py-2" />
          <textarea name="summary" placeholder="Summary" className="px-3 py-2 col-span-2 h-24" />
          <input name="bullet" placeholder="Impact bullet" className="px-3 py-2 col-span-2" />
          <input name="skills" placeholder="Skills, comma separated" className="px-3 py-2 col-span-2" />
          <input name="metric" placeholder="Signature metric" className="px-3 py-2 col-span-2" />
          <button className="col-span-2 bg-ink text-bg py-2">Save resume</button>
        </form>
      ) : (
        <form onSubmit={savePrefs} className="mt-8 grid grid-cols-2 gap-4 bg-surface/80 border border-raised p-6">
          <input name="titles" placeholder="Target titles, comma separated" required className="px-3 py-2 col-span-2" />
          <input name="min_salary" type="number" placeholder="Min salary" className="px-3 py-2" />
          <input name="threshold" type="number" defaultValue={85} className="px-3 py-2" />
          <input name="cap" type="number" defaultValue={10} className="px-3 py-2" />
          <input name="blacklist" placeholder="Company blacklist" className="px-3 py-2" />
          <label className="col-span-2 text-sm text-mute flex items-center gap-2">
            <input name="remote_only" type="checkbox" defaultChecked /> Remote only
          </label>
          <button className="col-span-2 bg-ink text-bg py-2">Finish onboarding</button>
        </form>
      )}
    </Shell>
  );
}
