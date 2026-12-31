import { Logo } from "./Logo";

const STEPS = [
  { label: "Discover", detail: "Match roles to the resume" },
  { label: "Review", detail: "Hold the PDF for approval" },
  { label: "Apply", detail: "Submit only after the check" },
];

export function AuthCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="relative z-10 min-h-screen grid lg:grid-cols-[1.15fr_0.85fr]">
      <section className="px-8 py-12 lg:px-16 lg:py-16 flex flex-col justify-between gap-12">
        <Logo />
        <div className="max-w-xl">
          <h1 className="font-display text-5xl lg:text-6xl font-medium tracking-tight leading-[1.05]">
            Find the role.
            <br />
            Review the packet.
            <br />
            Then apply.
          </h1>
          <p className="mt-6 text-lg text-mute max-w-md">
            RaptorScout discovers matching jobs, tailors an ATS resume, and waits for your review before anything is submitted.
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
          <dl className="mt-10 grid grid-cols-3 gap-4 max-w-lg">
            <div>
              <dt className="text-sm text-mute">Match floor</dt>
              <dd className="font-display text-3xl mt-1">85%</dd>
            </div>
            <div>
              <dt className="text-sm text-mute">Daily cap</dt>
              <dd className="font-display text-3xl mt-1">10</dd>
            </div>
            <div>
              <dt className="text-sm text-mute">Review first</dt>
              <dd className="font-display text-3xl mt-1">On</dd>
            </div>
          </dl>
        </div>
        <p className="text-sm text-mute">MFA is required before auto-apply or stored portal credentials.</p>
      </section>
      <section className="px-8 py-12 lg:px-14 lg:py-16 flex items-center border-t lg:border-t-0 lg:border-l border-raised/60 bg-bg/70">
        <div className="w-full max-w-md">
          <h2 className="font-display text-3xl font-medium tracking-tight">{title}</h2>
          <div className="mt-8">{children}</div>
        </div>
      </section>
    </div>
  );
}
