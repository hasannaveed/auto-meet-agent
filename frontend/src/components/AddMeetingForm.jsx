import { useState } from "react";

function toLocalInputValue(date) {
  const pad = (n) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
    date.getHours()
  )}:${pad(date.getMinutes())}`;
}

const defaultWhen = () => {
  const d = new Date(Date.now() + 15 * 60 * 1000); // default: 15 min from now
  d.setSeconds(0, 0);
  return toLocalInputValue(d);
};

export default function AddMeetingForm({ onSubmit, onCancel, submitting, error }) {
  const [title, setTitle] = useState("");
  const [link, setLink] = useState("");
  const [when, setWhen] = useState(defaultWhen);
  const [duration, setDuration] = useState(60);

  function handleSubmit(e) {
    e.preventDefault();
    // `when` is already local wall-clock time ("YYYY-MM-DDTHH:MM") from the
    // datetime-local input. Send it as-is (no UTC conversion) — the backend
    // and the bot both work in naive local time, matching the machine's clock.
    const joinAtDate = new Date(when);
    if (Number.isNaN(joinAtDate.getTime()) || joinAtDate < new Date()) {
      onSubmit(null, "Pick a time that hasn't happened yet.");
      return;
    }
    onSubmit({
      title: title.trim() || "Manual Meeting",
      link: link.trim(),
      joinAt: `${when}:00`,
      durationMinutes: Number(duration) || 60,
    });
  }

  return (
    <form className="add-form" onSubmit={handleSubmit}>
      <div className="field">
        <label htmlFor="title">Meeting name</label>
        <input
          id="title"
          type="text"
          placeholder="Guest lecture, 1:1 sync…"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
        />
      </div>

      <div className="field">
        <label htmlFor="link">Meet link</label>
        <input
          id="link"
          type="text"
          placeholder="https://meet.google.com/abc-defg-hij"
          value={link}
          onChange={(e) => setLink(e.target.value)}
          required
        />
      </div>

      <div className="field-row">
        <div className="field">
          <label htmlFor="when">Join at</label>
          <input id="when" type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} required />
        </div>
        <div className="field field-narrow">
          <label htmlFor="duration">Duration (min)</label>
          <input
            id="duration"
            type="number"
            min="5"
            step="5"
            value={duration}
            onChange={(e) => setDuration(e.target.value)}
          />
        </div>
      </div>

      {error && <p className="form-error">{error}</p>}

      <div className="form-actions">
        <button type="button" className="btn btn-ghost" onClick={onCancel}>
          Cancel
        </button>
        <button type="submit" className="btn btn-primary" disabled={submitting}>
          {submitting ? "Scheduling…" : "Schedule meeting"}
        </button>
      </div>
    </form>
  );
}
