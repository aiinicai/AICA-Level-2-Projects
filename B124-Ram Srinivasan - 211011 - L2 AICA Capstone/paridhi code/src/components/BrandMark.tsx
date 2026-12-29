import React from 'react';

interface BrandMarkProps {
  className?: string;
}

export const BrandMark: React.FC<BrandMarkProps> = ({ className = 'w-9 h-9' }) => (
  <svg
    viewBox="0 0 64 64"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    className={className}
    aria-hidden="true"
  >
    {/* Deep navy rounded badge */}
    <rect width="64" height="64" rx="14" fill="#0E1A3A" />

    {/* Closed outer perimeter frame (Paridhi boundary) */}
    <rect
      x="8.5"
      y="8.5"
      width="47"
      height="47"
      rx="11"
      stroke="#14A39A"
      strokeWidth="3.2"
    />

    {/* Subtle inner guard perimeter */}
    <rect
      x="13.5"
      y="13.5"
      width="37"
      height="37"
      rx="7.5"
      stroke="#14A39A"
      strokeOpacity="0.4"
      strokeWidth="1.2"
      strokeDasharray="3 2.5"
    />

    {/* Cardinal perimeter anchor nodes in marigold */}
    <circle cx="32" cy="8.5" r="2.4" fill="#F4A51C" stroke="#0E1A3A" strokeWidth="1" />
    <circle cx="55.5" cy="32" r="2.4" fill="#F4A51C" stroke="#0E1A3A" strokeWidth="1" />
    <circle cx="32" cy="55.5" r="2.4" fill="#F4A51C" stroke="#0E1A3A" strokeWidth="1" />
    <circle cx="8.5" cy="32" r="2.4" fill="#F4A51C" stroke="#0E1A3A" strokeWidth="1" />

    {/* Bold centered geometric "P" inside the perimeter */}
    <path
      fillRule="evenodd"
      clipRule="evenodd"
      d="M22.2 21.2C22.2 20.26 22.96 19.5 23.9 19.5H33.6C39.25 19.5 42.9 22.75 42.9 27.9C42.9 33.05 39.25 36.3 33.6 36.3H28.5V42.8C28.5 43.74 27.74 44.5 26.8 44.5H23.9C22.96 44.5 22.2 43.74 22.2 42.8V21.2ZM28.5 24.8V31H33.1C35.55 31 37.0 29.8 37.0 27.9C37.0 26.0 35.55 24.8 33.1 24.8H28.5Z"
      fill="#FFFFFF"
    />
  </svg>
);
