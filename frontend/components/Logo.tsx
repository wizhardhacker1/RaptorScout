export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-3">
      <img src="/logo.svg" alt="" width={compact ? 28 : 36} height={compact ? 28 : 36} />
      {!compact && (
        <div>
          <div className="text-lg tracking-[0.18em] uppercase">RaptorScout</div>
          <div className="text-[11px] text-mute tracking-wide">Hands-off applications</div>
        </div>
      )}
    </div>
  );
}
