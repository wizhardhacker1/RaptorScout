import { Logo } from "./Logo";

const STEPS = [
  { label: "Discover", detail: "Match roles to the resume" },
  { label: "Auto-apply", detail: "Submit matches at or above the threshold" },
  { label: "Review", detail: "Only borderline or flagged jobs wait for you" },
];

type Defaults = {
  match_threshold: number;
  review_floor: number;
  daily_apply_cap: number;
  auto_approve: boolean;
};

async function loadDefaults(): Promise<Defaults> {
  const base = process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:8000";
  try {
    const res = await fetch(`${base}/api/defaults`, { cache: "no-store" });
    if (res.ok) return res.json();
  } catch {
    // The login page still renders from the same defaults the API serves.
  }
  return {
    match_threshold: 85,
    review_floor: 70,
    daily_apply_cap: 10,
    auto_approve: true,
  };
}

export async function AuthCard({ title, children }: { title: string; children: React.ReactNode }) {
  const defaults = await loadDefaults();
  return (
    <div className="relative z-10 min-h-screen grid lg:grid-cols-[1.15fr_0.85fr]">
      <section className="px-8 py-12 lg:px-16 lg:py-16 flex flex-col justify-between gap-12">
        <Logo large tagline="Higher ground for your job search." />
        <div className="max-w-xl">
          <h1 className="font-display text-4xl lg:text-5xl font-medium tracking-tight leading-[1.08]">
            Find the role.
            <br />
            Auto-apply the match.
            <br />
            Review only exceptions.
          </h1>
          <p className="mt-5 text-base text-mute max-w-md">
            SierraX-RaptorScout discovers matching jobs, tailors an ATS resume, and auto-applies when the score is at or above your match threshold and quality checks pass. Review is only for borderline or flagged jobs.
          </p>
          <div className="mt-10 grid gap-3">
            {STEPS.map((step, index) => (
              <div
                key={step.label}
                className="pipeline-step flex items-center gap-4 rounded-2xl border border-raised/70 bg-surface/40 px-4 py-3"
                style={{ animationDelay: `${index * 1.4}s` }}
              >
                <span className="font-display text-2xl text-ink w-8">{index + 1}</span>
                <div>
                  <div className="text-ink">{step.label}</div>
                  <div className="text-sm text-mute">{step.detail}</div>
                </div>
              </div>
            ))}
          </div>
          <dl className="mt-10 grid grid-cols-2 lg:grid-cols-4 gap-4 max-w-xl">
            <div>
              <dt className="text-sm text-mute">Match threshold</dt>
              <dd className="font-display text-3xl mt-1">{defaults.match_threshold}%</dd>
            </div>
            <div>
              <dt className="text-sm text-mute">Review floor</dt>
              <dd className="font-display text-3xl mt-1">{defaults.review_floor}%</dd>
            </div>
            <div>
              <dt className="text-sm text-mute">Daily cap</dt>
              <dd className="font-display text-3xl mt-1">{defaults.daily_apply_cap}</dd>
            </div>
            <div>
              <dt className="text-sm text-mute">Auto-approve</dt>
              <dd className="font-display text-3xl mt-1">{defaults.auto_approve ? "On" : "Off"}</dd>
            </div>
          </dl>
        </div>
        <p className="text-sm text-mute">MFA is required before auto-apply or stored portal credentials.</p>
      </section>
      <section className="px-8 py-12 lg:px-14 lg:py-16 flex items-center border-t lg:border-t-0 lg:border-l border-raised/60 bg-bg/70">
        <div className="w-full max-w-md">
          <h2 className="font-display text-2xl font-medium tracking-tight">{title}</h2>
          <div className="mt-8">{children}</div>
        </div>
      </section>
    </div>
  );
}
