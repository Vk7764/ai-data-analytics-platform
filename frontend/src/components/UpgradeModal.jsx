// frontend/src/components/UpgradeModal.jsx
import { useState, useEffect } from "react";
import api from "../api";
import PremiumUpgrade from "./PremiumUpgrade";

function UpgradeModal() {
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [enabled, setEnabled] = useState(null);

  useEffect(() => {
    const handler = (e) => {
      setReason(e?.detail?.reason || "");
      setOpen(true);
    };
    window.addEventListener("open-upgrade", handler);
    return () => window.removeEventListener("open-upgrade", handler);
  }, []);

  useEffect(() => {
    if (!open) return;
    api
      .get("/payments/status")
      .then((res) => setEnabled(Boolean(res.data?.enabled)))
      .catch(() => setEnabled(false));
  }, [open]);

  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      onClick={() => setOpen(false)}
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(27, 36, 48, 0.45)",
        zIndex: 150,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: "16px",
      }}
    >
      <div
        className="dashboard-card"
        onClick={(e) => e.stopPropagation()}
        style={{ maxWidth: "480px", width: "100%", margin: 0 }}
      >
        <h3 style={{ marginTop: 0 }}>Premium feature ⭐</h3>
        {reason && <p className="subtitle">{reason}</p>}
        {enabled === false && (
          <p className="subtitle">Online payment is not available right now. Please try again later.</p>
        )}
        {enabled && <PremiumUpgrade isPremium={false} onUpgraded={() => window.location.reload()} />}
        <button className="logout-button" style={{ marginLeft: 0 }} onClick={() => setOpen(false)}>
          Not now
        </button>
      </div>
    </div>
  );
}

export default UpgradeModal;