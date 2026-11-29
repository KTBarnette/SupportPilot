import type { ReactNode } from "react";

const paths: Record<string, ReactNode> = {
  pilot: <><path d="m12 2 2.7 7.3L22 12l-7.3 2.7L12 22l-2.7-7.3L2 12l7.3-2.7L12 2Z"/><path d="m19 3 .5 1.5L21 5l-1.5.5L19 7l-.5-1.5L17 5l1.5-.5L19 3Z"/></>,
  chat: <path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H5l1.6-3.1A7.5 7.5 0 1 1 20 11.5Z"/>,
  mic: <><rect x="9" y="3" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3m-3 0h6"/></>,
  shield: <><path d="M12 22s7-3.2 7-9V5l-7-3-7 3v8c0 5.8 7 9 7 9Z"/><path d="m9 12 2 2 4-4"/></>,
  activity: <path d="M3 12h4l3-7 4 14 3-7h4"/>,
  book: <><path d="M4 18V5a2 2 0 0 1 2-2h13v15H6a2 2 0 0 0 0 4h13"/><path d="M8 7h7m-7 4h5"/></>,
  file: <><path d="M5 3h9l5 5v13H5zM14 3v5h5M8 12h8m-8 4h8"/></>,
  layers: <><path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5m-18 4 9 5 9-5"/></>,
  arrow: <path d="M4 12h15m-6-6 6 6-6 6"/>,
  send: <path d="M12 20V4m-6 6 6-6 6 6"/>,
  chevron: <path d="m6 9 6 6 6-6"/>,
  check: <path d="m5 12 4 4L19 6"/>,
  clock: <><circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3 2"/></>,
  refresh: <><path d="M4 12a8 8 0 0 1 13-6l3 3m0-5v5h-5M20 12a8 8 0 0 1-13 6l-3-3m0 5v-5h5"/></>,
  stop: <rect x="6" y="6" width="12" height="12" rx="2"/>,
  alert: <><path d="M12 4 3 20h18L12 4Zm0 6v4m0 3v.1"/></>,
};

export function Icon({ name, size = 18 }: { name: string; size?: number }) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</svg>;
}
