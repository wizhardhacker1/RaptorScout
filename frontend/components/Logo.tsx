export function Logo({
  compact = false,
  large = false,
  tagline = "",
}: {
  compact?: boolean;
  large?: boolean;
  tagline?: string;
}) {
  const size = compact ? 28 : large ? 68 : 34;
  return (
    <div className={`flex items-center ${large ? "gap-3 sm:gap-4" : "gap-3"}`}>
      <img src="/logo.svg" alt="" width={size} height={size} />
      {!compact && (
        <div>
          <div
            className={`font-display font-medium tracking-tight text-ink leading-tight ${
              large ? "whitespace-nowrap text-[1.45rem] sm:text-[2.1rem]" : "text-[1.05rem]"
            }`}
          >
            SierraX-RaptorScout
          </div>
          {tagline ? <div className="mt-1 text-sm text-mute">{tagline}</div> : null}
        </div>
      )}
    </div>
  );
}
