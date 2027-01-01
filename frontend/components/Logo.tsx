export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-3">
      <img src="/logo.svg" alt="" width={compact ? 28 : 34} height={compact ? 28 : 34} />
      {!compact && (
        <div>
          <div className="font-display text-[1.05rem] font-medium tracking-tight text-ink leading-tight">SierraX-RaptorScout</div>
          <div className="text-xs text-mute">Hands-off applications</div>
        </div>
      )}
    </div>
  );
}
