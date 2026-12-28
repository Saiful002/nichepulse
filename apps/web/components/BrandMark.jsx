export default function BrandMark({ className = "h-5 w-5" }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      className={className}
    >
      <circle cx="16" cy="16" r="11" stroke="currentColor" strokeOpacity="0.35" strokeWidth="2" />
      <circle cx="16" cy="16" r="6.5" stroke="currentColor" strokeOpacity="0.65" strokeWidth="2" />
      <path d="M16 16L24 8" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
      <circle cx="16" cy="16" r="2.4" fill="currentColor" />
      <circle cx="24" cy="8" r="2" fill="#5eead4" />
    </svg>
  );
}
