import { Logo } from "./Logo";

export function AuthCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="min-h-screen flex items-center justify-center px-6">
      <div className="w-full max-w-md bg-surface/90 border border-raised p-8 shadow-2xl">
        <Logo />
        <h1 className="mt-8 text-3xl font-medium tracking-tight">{title}</h1>
        <div className="mt-6">{children}</div>
      </div>
    </div>
  );
}
