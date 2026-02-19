"use client";

import { useEffect, useMemo, useState } from "react";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000";

export default function DashboardPage() {
  const [tickets, setTickets] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyTicketId, setBusyTicketId] = useState(null);

  const sortedTickets = useMemo(
    () => [...tickets].sort((a, b) => b.id - a.id),
    [tickets]
  );

  async function loadTickets() {
    setLoading(true);
    setError("");
    try {
      const response = await fetch(`${API_BASE_URL}/tickets`, {
        cache: "no-store",
      });
      if (!response.ok) {
        throw new Error(`Failed to fetch tickets (${response.status})`);
      }
      const data = await response.json();
      setTickets(data);
    } catch (err) {
      setError(err.message || "Failed to fetch tickets");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadTickets();
  }, []);

  async function assignTicket(ticketId) {
    const assignee = window.prompt("Assign to (name):");
    if (!assignee) return;

    setBusyTicketId(ticketId);
    setError("");
    try {
      const response = await fetch(`${API_BASE_URL}/tickets/${ticketId}/assign`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ assigned_to: assignee }),
      });
      if (!response.ok) {
        throw new Error(`Failed to assign (${response.status})`);
      }
      await loadTickets();
    } catch (err) {
      setError(err.message || "Failed to assign ticket");
    } finally {
      setBusyTicketId(null);
    }
  }

  async function markResolved(ticketId) {
    setBusyTicketId(ticketId);
    setError("");
    try {
      const response = await fetch(`${API_BASE_URL}/tickets/${ticketId}/status`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: "resolved" }),
      });
      if (!response.ok) {
        throw new Error(`Failed to update status (${response.status})`);
      }
      await loadTickets();
    } catch (err) {
      setError(err.message || "Failed to update ticket");
    } finally {
      setBusyTicketId(null);
    }
  }

  return (
    <main className="container">
      <section className="header">
        <h1>ServiceLoop Tickets</h1>
        <button onClick={loadTickets} disabled={loading}>
          {loading ? "Loading..." : "Refresh"}
        </button>
      </section>

      {error && <p className="error">{error}</p>}

      <div className="tableWrap">
        <table>
          <thead>
            <tr>
              <th>ID</th>
              <th>Rating</th>
              <th>Review Text</th>
              <th>Urgency</th>
              <th>Status</th>
              <th>Assigned To</th>
              <th>Actions</th>
            </tr>
          </thead>
          <tbody>
            {!loading && sortedTickets.length === 0 && (
              <tr>
                <td colSpan="7">No tickets yet.</td>
              </tr>
            )}
            {sortedTickets.map((ticket) => (
              <tr key={ticket.id}>
                <td>{ticket.id}</td>
                <td>{ticket.rating}</td>
                <td>{ticket.review_text || "-"}</td>
                <td>
                  <span className={`badge ${ticket.urgency || "low"}`}>
                    {ticket.urgency || "low"}
                  </span>
                </td>
                <td>{ticket.status}</td>
                <td>{ticket.assigned_to || "-"}</td>
                <td>
                  <div className="actions">
                    <button
                      onClick={() => assignTicket(ticket.id)}
                      disabled={busyTicketId === ticket.id}
                    >
                      Assign
                    </button>
                    <button
                      onClick={() => markResolved(ticket.id)}
                      disabled={busyTicketId === ticket.id || ticket.status === "resolved"}
                    >
                      Mark Resolved
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </main>
  );
}

