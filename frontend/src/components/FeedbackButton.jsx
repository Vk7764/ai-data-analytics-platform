// frontend/src/components/FeedbackButton.jsx
import { useState } from "react";
import api from "../api";
import { errorDetail } from "../utils";

function FeedbackButton() {
  const [open, setOpen] = useState(false);
  const [category, setCategory] = useState("feedback");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState(null);

  const submit = async (e) => {
    e.preventDefault();
    if (message.trim().length < 5) {
      setStatus({ type: "error", text: "Please write at least 5 characters." });
      return;
    }
    setBusy(true);
    setStatus(null);
    try {
      await api.post("/feedback", { category, message: message.trim(), page: window.location.pathname });
      setStatus({ type: "ok", text: "Thank you! Your feedback was sent." });
      setMessage("");
    } catch (err) {
      setStatus({ type: "error", text: errorDetail(err, "Could not send feedback.") });
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <button
        type="button"
        onClick={() => { setOpen(true); setStatus(null); }}
        style={{ position: "fixed", right: 16, bottom: 16, zIndex: 140, marginLeft: 0, borderRadius: 999 }}
      >
        💬 Feedback
      </button>

      {open && (
        <div
          role="dialog"
          aria-modal="true"
          onClick={() => setOpen(false)}
          style={{
            position: "fixed", inset: 0, background: "rgba(27, 36, 48, 0.45)", zIndex: 150,
            display: "flex", alignItems: "center", justifyContent: "center", padding: 16,
          }}
        >
          <form
            className="dashboard-card"
            onClick={(e) => e.stopPropagation()}
            onSubmit={submit}
            style={{ maxWidth: 460, width: "100%", margin: 0 }}
          >
            <h3 style={{ marginTop: 0 }}>Send feedback or report a bug</h3>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              style={{ width: "100%", padding: "10px", marginBottom: 10, border: "1px solid var(--line)", borderRadius: 6 }}
            >
              <option value="feedback">General feedback</option>
              <option value="bug">Bug report</option>
              <option value="idea">Feature idea</option>
              <option value="question">Question</option>
            </select>
            <textarea
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              maxLength={2000}
              rows={6}
              placeholder="What happened, or what should we improve? Please do not paste passwords or private data."
              style={{ width: "100%", padding: 10, border: "1px solid var(--line)", borderRadius: 6, fontFamily: "inherit", boxSizing: "border-box" }}
            />
            {status && (
              <p className={status.type === "ok" ? "success-text" : "error-text"}>{status.text}</p>
            )}
            <div className="button-group" style={{ marginTop: 12 }}>
              <button type="submit" disabled={busy} style={{ marginLeft: 0 }}>
                {busy ? "Sending..." : "Send"}
              </button>
              <button type="button" className="logout-button" onClick={() => setOpen(false)}>
                Close
              </button>
            </div>
          </form>
        </div>
      )}
    </>
  );
}

export default FeedbackButton;