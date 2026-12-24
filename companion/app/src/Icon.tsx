const paths = {
  compass:
    "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM16.6 7.4l-2.7 6.5-6.5 2.7 2.7-6.5Z",
  history: "M3 4v5h5M3.5 9A9 9 0 1 1 4 16M12 7v5l3 2",
  settings:
    "M9.8 2h4.4l.7 2.7 2.3 1.4 2.8-.7 2.1 3.8-2 2v2l2 2-2.1 3.7-2.8-.7-2.3 1.3-.7 2.5H9.8l-.7-2.5-2.3-1.3-2.8.7-2.1-3.7 2-2v-2l-2-2L4 5.4l2.8.7 2.3-1.4ZM15.3 12a3.3 3.3 0 1 1-6.6 0 3.3 3.3 0 1 1 6.6 0Z",
  upload: "M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4M12 15V3m-5 5 5-5 5 5",
  download: "M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4M12 3v12m-5-5 5 5 5-5",
  gavel:
    "M3 21h10m-9-3h8M7 9l6-6 5 5-6 6ZM6 8l7 7M12 2l7 7m-4 2 6 6a1.5 1.5 0 0 1-2 2l-6-6",
  "arrow-up-right": "M5 19 19 5M6 5h13v13",
  "folder-open": "M2 18V5h8l3 3h8v3M2 19h17l3-8H5Z",
  "key-round": "M15 14a6 6 0 1 0-5-5l-8 8v5h5v-3h3v-3h2l2-2ZM17 7h.01",
  "shield-check":
    "M12 2Q8 5 4 5v7q0 6 8 10 8-4 8-10V5q-4 0-8-3ZM8.5 12l2.3 2.5L16 9",
  check: "M5 12.5 10 17 19 7",
  warning: "M12 5v9m0 4v.2",
  clock: "M12 5v7l4 3",
};
export type IconName = keyof typeof paths;
export function Icon({ name }: { name: IconName }) {
  return (
    <svg
      className="mf-icon"
      viewBox="0 0 24 24"
      aria-hidden="true"
      fill="none"
      stroke="currentColor"
      strokeLinejoin="round"
      strokeLinecap="round"
      strokeWidth={name === "check" ? 2.5 : 1.7}
    >
      <path d={paths[name]} />
    </svg>
  );
}
