export function StarrLogo({ size = 36, className = '' }: { size?: number; className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 64 64"
      width={size}
      height={size}
      fill="none"
      className={className}
      aria-label="Starr Health logo"
    >
      <defs>
        <linearGradient id="starrShieldGrad" x1="0" y1="0" x2="64" y2="64" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#0D9488" />
          <stop offset="55%" stopColor="#0891B2" />
          <stop offset="100%" stopColor="#0F766E" />
        </linearGradient>
        <linearGradient id="starrShine" x1="0" y1="0" x2="0" y2="64" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.28" />
          <stop offset="50%" stopColor="#FFFFFF" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path
        d="M32 4L10 13.5V30.5C10 44.8 19.6 55.9 32 60C44.4 55.9 54 44.8 54 30.5V13.5L32 4Z"
        fill="url(#starrShieldGrad)"
      />
      <path
        d="M32 4L10 13.5V30.5C10 44.8 19.6 55.9 32 60C44.4 55.9 54 44.8 54 30.5V13.5L32 4Z"
        fill="url(#starrShine)"
      />
      <path
        d="M27.5 19H36.5V27.5H45V36.5H36.5V45H27.5V36.5H19V27.5H27.5V19Z"
        fill="white"
        fillOpacity="0.96"
      />
      <path
        d="M16 32H24L27.5 26.5L32 37L35.5 29.5L38 32H48"
        stroke="#0D9488"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}
