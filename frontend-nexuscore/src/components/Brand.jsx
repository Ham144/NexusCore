export const BRAND_NAME = "CSI BOT";
export const BRAND_LINE = "CSI WORK";

export default function Brand({ markClass = "h-9 w-9", compact = false }) {
  return (
    <div className="flex min-w-0 items-center gap-2.5">
      <img src="/favicon.svg" alt="" className={`${markClass} shrink-0 rounded-[0.7rem]`} />
      {compact ? null : (
        <div className="min-w-0">
          <p className="truncate text-sm font-bold tracking-wide text-ink">{BRAND_NAME}</p>
          <p className="truncate text-xs text-ink-soft">{BRAND_LINE}</p>
        </div>
      )}
    </div>
  );
}
