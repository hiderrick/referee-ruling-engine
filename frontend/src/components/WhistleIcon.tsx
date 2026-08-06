// Simple cartoon referee whistle, drawn to sit inside neobrutalist borders.
export function WhistleIcon({ className = "" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 64 48"
      className={className}
      role="img"
      aria-label="Referee whistle"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
    >
      {/* body */}
      <path
        d="M6 18h34a10 10 0 1 1-10 16H20a14 14 0 0 1-14-14v-2Z"
        fill="var(--whistle)"
        stroke="var(--ink)"
        strokeWidth="3"
        strokeLinejoin="round"
      />
      {/* mouthpiece */}
      <rect
        x="40"
        y="14"
        width="18"
        height="9"
        rx="2"
        fill="var(--whistle)"
        stroke="var(--ink)"
        strokeWidth="3"
      />
      {/* pea hole */}
      <circle
        cx="30"
        cy="30"
        r="4.5"
        fill="var(--paper)"
        stroke="var(--ink)"
        strokeWidth="3"
      />
    </svg>
  );
}
