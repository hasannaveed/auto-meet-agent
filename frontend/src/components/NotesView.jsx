import { useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import { getNotes, getTranscript } from "../api";

export default function NotesView({ meetingId }) {
  const [notes, setNotes] = useState(null);
  const [transcript, setTranscript] = useState(null);
  const [showTranscript, setShowTranscript] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    getNotes(meetingId)
      .then((res) => setNotes(res.notes))
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [meetingId]);

  function handleShowTranscript() {
    setShowTranscript(true);
    if (transcript === null) {
      getTranscript(meetingId)
        .then((res) => setTranscript(res.transcript))
        .catch((err) => setTranscript(`Couldn't load transcript: ${err.message}`));
    }
  }

  if (loading) return <p className="notes-loading">Loading notes…</p>;
  if (error) return <p className="notes-error">{error}</p>;

  return (
    <div className="notes-view">
      <div className="notes-markdown">
        <ReactMarkdown>{notes}</ReactMarkdown>
      </div>

      {!showTranscript ? (
        <button type="button" className="btn btn-ghost btn-small" onClick={handleShowTranscript}>
          View raw transcript
        </button>
      ) : (
        <details className="transcript" open>
          <summary>Raw transcript</summary>
          <pre>{transcript ?? "Loading…"}</pre>
        </details>
      )}
    </div>
  );
}
