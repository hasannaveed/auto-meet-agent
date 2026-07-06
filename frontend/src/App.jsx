import { useCallback, useEffect, useState } from "react";
import AddMeetingForm from "./components/AddMeetingForm";
import MeetingSection from "./components/MeetingSection";
import { cancelMeeting, createMeeting, listMeetings } from "./api";
import { SECTION_ORDER } from "./format";
import "./App.css";

const POLL_MS = 5000;

function useClock() {
  const [now, setNow] = useState(new Date());
  useEffect(() => {
    const id = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(id);
  }, []);
  return now;
}

export default function App() {
  const [meetings, setMeetings] = useState([]);
  const [loadError, setLoadError] = useState(null);
  const [showForm, setShowForm] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState(null);
  const clock = useClock();

  const refresh = useCallback(() => {
    listMeetings()
      .then((data) => {
        setMeetings(data);
        setLoadError(null);
      })
      .catch((err) => setLoadError(err.message));
  }, []);

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, POLL_MS);
    return () => clearInterval(id);
  }, [refresh]);

  async function handleCreate(payload, validationError) {
    if (validationError) {
      setFormError(validationError);
      return;
    }
    setSubmitting(true);
    setFormError(null);
    try {
      await createMeeting(payload);
      setShowForm(false);
      refresh();
    } catch (err) {
      setFormError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCancel(id) {
    try {
      await cancelMeeting(id);
      refresh();
    } catch (err) {
      setLoadError(err.message);
    }
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="brand-dot" aria-hidden="true" />
          <span className="brand-name">Auto Meet Agent</span>
        </div>
        <div className="topbar-right">
          <span className="clock">
            {clock.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
          </span>
          <button type="button" className="btn btn-primary" onClick={() => setShowForm((v) => !v)}>
            {showForm ? "Close" : "+ New meeting"}
          </button>
        </div>
      </header>

      {showForm && (
        <AddMeetingForm
          onSubmit={handleCreate}
          onCancel={() => setShowForm(false)}
          submitting={submitting}
          error={formError}
        />
      )}

      <main className="log">
        {loadError && <p className="load-error">Couldn't reach the agent: {loadError}</p>}

        {!loadError && meetings.length === 0 && (
          <p className="empty">
            No meetings yet. Schedule one above and the agent will join it at the right time.
          </p>
        )}

        {SECTION_ORDER.map(({ status, label }) => (
          <MeetingSection
            key={status}
            label={label}
            meetings={meetings.filter((m) => m.status === status)}
            onCancel={handleCancel}
          />
        ))}
      </main>
    </div>
  );
}
