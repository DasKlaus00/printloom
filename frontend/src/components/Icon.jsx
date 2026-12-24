import React from 'react'

/* Einfarbige Linien-Symbole im Stil der Seitenleiste (24er-Raster, currentColor), statt
   bunter Emoji. Immer neben Text oder in einer Taste mit aria-label — darum
   aria-hidden. */
const PATHS = {
  camera:    <><path d="M3 8h4l2-3h6l2 3h4v11H3z"/><circle cx="12" cy="13" r="3.5"/></>,
  stop:      <rect x="6" y="6" width="12" height="12" rx="1"/>,
  lock:      <><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></>,
  unlock:    <><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 7.5-2"/></>,
  folder:    <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>,
  layers:    <><path d="M12 3 3 8l9 5 9-5z"/><path d="m3 13 9 5 9-5"/></>,
  box:       <><path d="M3 8 12 3l9 5v8l-9 5-9-5z"/><path d="M3 8l9 5 9-5M12 13v8"/></>,
  printer:   <><path d="M7 9V3h10v6"/><rect x="3" y="9" width="18" height="8" rx="1"/><path d="M7 14h10v7H7z"/></>,
  search:    <><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></>,
  plug:      <><path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0z"/><path d="M12 17v4"/></>,
  arm:       <><path d="M4 21h9M8 21v-5l-3-7 7-4 4 4"/><circle cx="5" cy="9" r="1.5"/><path d="m16 9 4-1M16 9l1 4"/></>,
  ruler:     <><path d="M3 17 17 3l4 4L7 21z"/><path d="m7 13 2 2M10 10l2 2M13 7l2 2"/></>,
  door:      <><path d="M6 21V3h12v18M3 21h18"/><circle cx="14.5" cy="12" r=".8"/></>,
  arrowRight:<path d="M4 12h16M14 6l6 6-6 6"/>,
  arrowUp:   <path d="M12 20V4M6 10l6-6 6 6"/>,
  arrowDown: <path d="M12 4v16M6 14l6 6 6-6"/>,
  globe:     <><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/></>,
  repeat:    <><path d="M17 3l3 3-3 3"/><path d="M4 11V9a3 3 0 0 1 3-3h13M7 21l-3-3 3-3"/><path d="M20 13v2a3 3 0 0 1-3 3H4"/></>,
  fan:       <><circle cx="12" cy="12" r="2"/><path d="M12 10c-1-6 6-8 6-3 0 3-3 4-4 4M14 13c5 2 3 9-1 7-3-2-2-5-1-6M10 13c-4 4-10 0-6-3 3-2 5 0 6 1"/></>,
  home:      <path d="M3 11 12 3l9 8M5 10v11h14V10"/>,
  clock:     <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
  calendar:  <><rect x="3" y="5" width="18" height="16" rx="1"/><path d="M3 10h18M8 3v4M16 3v4"/></>,
  chart:     <path d="M4 20V11M10 20V4M16 20v-7M21 20H3"/>,
  hand:      <path d="M8 13V5a1.5 1.5 0 0 1 3 0v6-7a1.5 1.5 0 0 1 3 0v7-5a1.5 1.5 0 0 1 3 0v9a7 7 0 0 1-7 7c-3 0-5-2-7-7-1-2 1-3 2-2z"/>,
  wrench:    <path d="M14.5 6a4.500 4.5 0 0 0-6 6L3 17.500 6.5 21l5.500-5.500a4.500 4.500 0 0 0 6-6L15 12l-3-3z"/>,
  shield:    <path d="M12 3 4 6v6c0 5 4 8 8 9 4-1 8-4 8-9V6z"/>,
  weight:    <path d="M3 9v6M6 6v12M18 6v12M21 9v6M6 12h12"/>,
  hourglass: <path d="M6 3h12M6 21h12M7 3c0 6 10 8 10 12v6M17 3c0 6-10 8-10 12v6"/>,
  forward:   <path d="m4 6 8 6-8 6zM13 6l8 6-8 6z"/>,
  ban:       <><circle cx="12" cy="12" r="9"/><path d="m6 6 12 12"/></>,
}

export default function Icon({ name, size = 14, className = '' }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"
      className={`inline-block shrink-0 align-[-0.15em] ${className}`}>
      {PATHS[name]}
    </svg>
  )
}
