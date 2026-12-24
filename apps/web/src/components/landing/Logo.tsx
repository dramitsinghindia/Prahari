import clsx from 'clsx';

interface LogoProps {
  size?: number;
  withWordmark?: boolean;
  className?: string;
}

/**
 * The Prahari mark, inline: a "P" hung from a Devanagari headline (the bar
 * Hindi letters hang from) with a watching eye in the bowl. The letter takes
 * `currentColor`, so it follows the surface it sits on.
 */
export function Logo({ size = 36, withWordmark = false, className }: LogoProps) {
  return (
    <span className={clsx('inline-flex items-center gap-3', className)}>
      <svg
        viewBox="0 0 64 64"
        width={size}
        height={size}
        aria-hidden="true"
        className="shrink-0"
      >
        <path
          d="M7 10H57M19 10V57M19 41H33.5A15.5 15.5 0 0 0 33.5 10"
          fill="none"
          stroke="currentColor"
          strokeWidth="8"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle cx="33.5" cy="25.5" r="5.5" fill="#34D399" />
      </svg>
      {withWordmark && (
        <span className="flex items-baseline gap-2 leading-none">
          <span className="font-velvet-display text-xl font-normal tracking-tight text-velvet-content-primary">
            Prahari
          </span>
          <span className="text-xs font-medium text-velvet-content-tertiary">open-source</span>
        </span>
      )}
    </span>
  );
}
