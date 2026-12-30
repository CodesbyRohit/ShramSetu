"use client";

import type { ButtonHTMLAttributes, ReactNode } from "react";

const paths = {
  mic: "M12 15a4 4 0 0 0 4-4V6a4 4 0 0 0-8 0v5a4 4 0 0 0 4 4Zm7-4a7 7 0 0 1-14 0M12 18v4m-4 0h8",
  speaker: "M4 9v6h4l6 5V4L8 9H4Zm13-1a5 5 0 0 1 0 8m2.5-11a9 9 0 0 1 0 14",
  check: "m4 13 5 5L20 6",
  question: "M8 8a4 4 0 1 1 5.5 3.7c-1 .4-1.5 1.2-1.5 2.3v.5M12 19v.5",
  name: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Zm-8 9a8 8 0 0 1 16 0",
  skills: "m14 6 4 4M3 21l9-9m0-6 3-3 6 6-3 3-6-6Z",
  experience_months: "M5 5h14v16H5V5Zm0 5h14M9 3v4m6-4v4",
  location: "M12 22s7-7.5 7-13a7 7 0 1 0-14 0c0 5.500 7 13 7 13Zm0-10a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z",
  daily_wage_paise: "M6 4h12M6 9h12M14 21 6 13h3a4.500 4.500 0 0 0 0-9",
};
export type IconName = keyof typeof paths;

export function Icon({ name, size = 24 }: { name: IconName; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.2}
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={paths[name]} />
    </svg>
  );
}

const looks = {
  main: "min-h-16 w-full bg-ink px-5 text-xl font-bold text-white disabled:bg-soft",
  plain: "min-h-14 border-2 border-ink bg-page px-4 text-lg font-semibold",
  quiet: "min-h-12 font-semibold underline underline-offset-4",
  danger: "min-h-14 w-full bg-margin px-4 text-lg font-bold text-white",
};

export function Button({ look = "plain", className = "", ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { look?: keyof typeof looks }) {
  return <button type="button" className={`rounded-md ${looks[look]} ${className}`} {...rest} />;
}

/** One line of the register: icon in the margin, words to the right of the red line. */
export function Row({ icon, children, tone = "" }: { icon?: IconName; children: ReactNode; tone?: string }) {
  return (
    <div className={`ledger-row ${tone}`}>
      <div>{icon && <Icon name={icon} />}</div>
      <div>{children}</div>
    </div>
  );
}

export const inputBox = "min-h-14 w-full rounded-md border-2 border-ink bg-page px-3 text-xl";

export function Alert({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="border-l-8 border-margin bg-page px-4 py-3 text-lg font-semibold">
      {children}
    </p>
  );
}
