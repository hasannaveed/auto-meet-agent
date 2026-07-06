export function formatTime(iso) {
  const d = new Date(iso);
  return d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", hour12: false });
}

export function formatDay(iso) {
  const d = new Date(iso);
  const today = new Date();
  const tomorrow = new Date(today);
  tomorrow.setDate(today.getDate() + 1);

  const sameDay = (a, b) =>
    a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();

  if (sameDay(d, today)) return "Today";
  if (sameDay(d, tomorrow)) return "Tomorrow";
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

export function shortLink(link) {
  const match = link.match(/meet\.google\.com\/([a-z0-9-]+)/i);
  return match ? match[1] : link.replace(/^https?:\/\//, "");
}

export const STATUS_META = {
  pending: { label: "Upcoming" },
  joined: { label: "In progress" },
  processing: { label: "Processing" },
  done: { label: "Done" },
  missed: { label: "Missed" },
  failed: { label: "Failed" },
};

export const SECTION_ORDER = [
  { status: "joined", label: "In progress" },
  { status: "processing", label: "Processing" },
  { status: "pending", label: "Upcoming" },
  { status: "done", label: "Completed" },
  { status: "missed", label: "Missed" },
  { status: "failed", label: "Failed" },
];
