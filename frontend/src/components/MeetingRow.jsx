import { useState } from "react";
import { formatDay, formatTime, shortLink } from "../format";
import NotesView from "./NotesView";

export default function MeetingRow({ meeting, onCancel }) {
  const [expanded, setExpanded] = useState(false);
  const { id, title, link, join_at, duration_minutes, status, summary, error } = meeting;

  const canExpand = status === "done";
  const canCancel = status === "pending";

  return (
    <li className={`row row-${status}`}>
      <span className="signal" aria-hidden="true" />
      <div className="row-body">
        <div className="row-top">
          <span className="when">
            <span className="time">{formatTime(join_at)}</span>
            <span className="day">{formatDay(join_at)}</span>
          </span>
          <h3 className="title">{title}</h3>
          <span className={`badge badge-${status}`}>
            {status === "joined" && <span className="dot" aria-hidden="true" />}
            {status.charAt(0).toUpperCase() + status.slice(1)}
          </span>
        </div>

        <div className="row-meta">
          <a className="link" href={link} target="_blank" rel="noreferrer">
            {shortLink(link)}
          </a>
          <span className="duration">{duration_minutes} min</span>

          {canCancel && (
            <button type="button" className="btn-link" onClick={() => onCancel(id)}>
              Cancel
            </button>
          )}
          {canExpand && (
            <button type="button" className="btn-link" onClick={() => setExpanded((v) => !v)}>
              {expanded ? "Hide notes" : "View notes"}
            </button>
          )}
        </div>

        {status === "done" && summary && <p className="summary-preview">{summary}</p>}
        {status === "failed" && error && <p className="row-error">{error}</p>}

        {expanded && canExpand && <NotesView meetingId={id} />}
      </div>
    </li>
  );
}
