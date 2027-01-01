/** Line drawings in a box of 20 by 20. */

const DRAWN = {
  home: "M3 9.5 10 3.5l7 6M5 8.5V16h10V8.5",
  saved: "M4 3.5h9.5l3 3v10H4zM7 3.5v4h5.5v-4M6.5 16.5v-5.5h7.5v5.5",
  friendly: "M10 3.2c4.4 0 7 3.1 7 6.8s-2.6 6.8-7 6.8S3 13.7 3 10s2.6-6.8 7-6.8ZM6.5 10h7M8.3 8.4v3.2M11.7 8.4v3.2",
  draft: "M5 3.5h10v13H5zM8 7.5h4M8 10h4M8 12.5h2.5",
  cup: "M6 3.5h8v5a4 4 0 0 1-8 0zM6 5H3.5c0 3 1 4 2.8 4.2M14 5h2.5c0 3-1 4-2.8 4.2M10 12.5V15M7 16.5h6",
  tournament: "M3.5 4H8v5h4M3.5 15H8v-6M12 9h4.5",
  season: "M3.5 5h13v11.5h-13zM3.5 8.5h13M7 3v3.5M13 3v3.5",
  classics: "M10 3.5a6.5 6.5 0 1 1-6.2 4.6M3.5 4v4.2h4.2M10 6.5V10l2.6 1.8",
  trophies: "M4 16.5h12M6 16.5V9h8v7.5M8 9V5.5h4V9",
  exhibition: "M10 3.2l2 4.3 4.7.6-3.4 3.2.8 4.6-4.1-2.2-4.1 2.2.8-4.6-3.4-3.2 4.7-.6z",
  sound: "M4 8v4h3l4 3.5v-11L7 8zM13.5 7.5c1.3 1.4 1.3 3.6 0 5M15.6 5.5c2.4 2.5 2.4 6.5 0 9",
  silent: "M4 8v4h3l4 3.5v-11L7 8zM13.5 8l3.5 4M17 8l-3.5 4",
};

export const icon = name =>
  `<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${DRAWN[name] || ""}"/></svg>`;
