/** The stars somebody has earned in a real match of the past. */

const STAR = "M12 1.8l3 6.5 7.1.8-5.3 4.8 1.5 7L12 17.4l-6.3 3.5 1.5-7L1.9 9.1l7.1-.8z";

export const star = earned => `<svg class="star ${earned ? "earned" : ""}" viewBox="0 0 24 24" aria-hidden="true"><path d="${STAR}"/></svg>`;

export const stars = (earned, most) =>
  `<span class="stars" role="img" aria-label="${earned} of ${most} stars">${Array.from({ length: most }, (_, i) => star(i < earned)).join("")}</span>`;
