const BASE = "/api";

async function request(path, options) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${res.status})`);
  }
  return res.json();
}

export function listMeetings() {
  return request("/meetings");
}

export function createMeeting({ title, link, joinAt, durationMinutes }) {
  return request("/meetings", {
    method: "POST",
    body: JSON.stringify({
      title,
      link,
      join_at: joinAt,
      duration_minutes: durationMinutes,
    }),
  });
}

export function cancelMeeting(id) {
  return request(`/meetings/${id}`, { method: "DELETE" });
}

export function getNotes(id) {
  return request(`/meetings/${id}/notes`);
}

export function getTranscript(id) {
  return request(`/meetings/${id}/transcript`);
}
