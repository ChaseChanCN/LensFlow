const paths = {
  menu: 'M4 6h16M4 12h16M4 18h16',
  bell: 'M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4',
  user: 'M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21v-2a8 8 0 0 1 16 0v2',
  home: 'm3 11 9-8 9 8M5 10v11h14V10M9 21v-7h6v7',
  orders: 'M6 3h12v18H6zM9 7h6M9 11h6M9 15h4',
  calendar: 'M4 5h16v16H4zM8 2v6M16 2v6M4 10h16M8 14h2m4 0h2',
  image: 'M3 4h18v16H3zM3 16l6-6 5 5 3-3 4 4M16 8h.01',
  store: 'M4 10v11h16V10M3 10l2-6h14l2 6H3Zm6 0V4m6 6V4m-6 17v-7h6v7',
  team: 'M10 7a3 3 0 1 1-6 0 3 3 0 0 1 6 0M20 7a3 3 0 1 1-6 0 3 3 0 0 1 6 0M1 21v-3a6 6 0 0 1 12 0v3m0-7a6 6 0 0 1 10 4v3',
  arrow: 'M4 12h16m-6-6 6 6-6 6',
  close: 'm6 6 12 12M18 6 6 18',
} as const
export function ConsoleIcon({ name, size = 20 }: { name: keyof typeof paths; size?: number }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false"><path d={paths[name]} /></svg>
}
