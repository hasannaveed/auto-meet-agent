import MeetingRow from "./MeetingRow";

export default function MeetingSection({ label, meetings, onCancel }) {
  if (meetings.length === 0) return null;

  return (
    <section className="section">
      <h2 className="section-label">
        {label} <span className="section-count">{meetings.length}</span>
      </h2>
      <ul className="rows">
        {meetings.map((m) => (
          <MeetingRow key={m.id} meeting={m} onCancel={onCancel} />
        ))}
      </ul>
    </section>
  );
}
