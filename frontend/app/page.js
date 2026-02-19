"use client";

import { useEffect, useMemo, useState } from "react";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000";

export default function DashboardPage() {
  const [token, setToken] = useState("");
  const [user, setUser] = useState(null);
  const [tickets, setTickets] = useState([]);
  const [loading, setLoading] = useState(false);
  const [busyTicketId, setBusyTicketId] = useState(null);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState("");
  const [syncMessage, setSyncMessage] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [restaurantName, setRestaurantName] = useState("");
  const [restaurantGooglePlaceId, setRestaurantGooglePlaceId] = useState("");
  const [syncUrl, setSyncUrl] = useState("");

  const sortedTickets = useMemo(
    () => [...tickets].sort((a, b) => b.id - a.id),
    [tickets]
  );

  useEffect(() => {
    const savedToken = window.localStorage.getItem("sl_token");
    const savedSyncUrl = window.localStorage.getItem("sl_sync_url") || "";
    setSyncUrl(savedSyncUrl);
    if (!savedToken) return;
    setToken(savedToken);
    bootstrapAuth(savedToken);
  }, []);

  async function bootstrapAuth(accessToken) {
    setLoading(true);
    setError("");
    try {
      const me = await fetchWithAuth("/auth/me", accessToken);
      setUser(me);
      await loadTickets(accessToken);
    } catch (err) {
      setToken("");
      setUser(null);
      setTickets([]);
      window.localStorage.removeItem("sl_token");
      setError(err.message || "Session expired. Please login again.");
    } finally {
      setLoading(false);
    }
  }

  async function fetchWithAuth(path, accessToken, options = {}) {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${accessToken}`,
        ...(options.headers || {}),
      },
      cache: "no-store",
    });

    if (!response.ok) {
      const details = await safeErrorMessage(response);
      throw new Error(details);
    }

    return response.status === 204 ? null : response.json();
  }

  async function safeErrorMessage(response) {
    try {
      const json = await response.json();
      if (json.detail) return `${json.detail} (${response.status})`;
    } catch (_err) {}
    return `Request failed (${response.status})`;
  }

  async function loadTickets(activeToken = token) {
    if (!activeToken) return;
    const data = await fetchWithAuth("/tickets", activeToken);
    setTickets(data);
  }

  async function register(e) {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const response = await fetch(`${API_BASE_URL}/auth/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email,
          password,
        }),
      });
      if (!response.ok) {
        throw new Error(await safeErrorMessage(response));
      }
      const data = await response.json();
      window.localStorage.setItem("sl_token", data.access_token);
      setToken(data.access_token);
      await bootstrapAuth(data.access_token);
    } catch (err) {
      setError(err.message || "Registration failed");
    } finally {
      setLoading(false);
    }
  }

  async function login(e) {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const response = await fetch(`${API_BASE_URL}/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!response.ok) {
        throw new Error(await safeErrorMessage(response));
      }
      const data = await response.json();
      window.localStorage.setItem("sl_token", data.access_token);
      setToken(data.access_token);
      await bootstrapAuth(data.access_token);
    } catch (err) {
      setError(err.message || "Login failed");
    } finally {
      setLoading(false);
    }
  }

  function logout() {
    window.localStorage.removeItem("sl_token");
    setToken("");
    setUser(null);
    setTickets([]);
    setError("");
  }

  async function createMyRestaurant(e) {
    e.preventDefault();
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      await fetchWithAuth("/me/restaurant", token, {
        method: "POST",
        body: JSON.stringify({
          name: restaurantName,
          google_place_id: restaurantGooglePlaceId || null,
        }),
      });
      const me = await fetchWithAuth("/auth/me", token);
      setUser(me);
      await loadTickets();
    } catch (err) {
      setError(err.message || "Failed to create restaurant");
    } finally {
      setLoading(false);
    }
  }

  async function assignTicket(ticketId) {
    const assignee = window.prompt("Assign to (name):");
    if (!assignee || !token) return;

    setBusyTicketId(ticketId);
    setError("");
    try {
      await fetchWithAuth(`/tickets/${ticketId}/assign`, token, {
        method: "PATCH",
        body: JSON.stringify({ assigned_to: assignee }),
      });
      await loadTickets();
    } catch (err) {
      setError(err.message || "Failed to assign ticket");
    } finally {
      setBusyTicketId(null);
    }
  }

  async function markResolved(ticketId) {
    if (!token) return;
    setBusyTicketId(ticketId);
    setError("");
    try {
      await fetchWithAuth(`/tickets/${ticketId}/status`, token, {
        method: "PATCH",
        body: JSON.stringify({ status: "resolved" }),
      });
      await loadTickets();
    } catch (err) {
      setError(err.message || "Failed to update ticket");
    } finally {
      setBusyTicketId(null);
    }
  }

  async function syncReviews() {
    if (!token) return;
    setSyncing(true);
    setError("");
    setSyncMessage("");
    try {
      const payload = { max_reviews: 5 };
      if (syncUrl.trim()) {
        payload.google_maps_url = syncUrl.trim();
        window.localStorage.setItem("sl_sync_url", syncUrl.trim());
      }
      const result = await fetchWithAuth("/reviews/sync", token, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setSyncMessage(
        `Sync complete: inserted ${result.inserted}, skipped ${result.skipped}.`
      );
      await loadTickets();
    } catch (err) {
      setError(err.message || "Sync failed");
    } finally {
      setSyncing(false);
    }
  }

  if (!token || !user) {
    return (
      <main className="container">
        <section className="authCard">
          <p className="eyebrow">ServiceLoop</p>
          <h1>Ops Dashboard Login</h1>
          <p className="muted">Login or create an account, then add one restaurant.</p>
          {error && <p className="error">{error}</p>}
          <form className="authForm" onSubmit={login}>
            <input
              type="email"
              placeholder="Email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
            <input
              type="password"
              placeholder="Password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={8}
            />
            <div className="actions">
              <button className="btnPrimary" type="submit" disabled={loading}>
                {loading ? "Loading..." : "Login"}
              </button>
            </div>
          </form>

          <hr />

          <form className="authForm" onSubmit={register}>
            <div className="actions">
              <button className="btnGhost" type="submit" disabled={loading}>
                {loading ? "Loading..." : "Register + Login"}
              </button>
            </div>
          </form>
        </section>
      </main>
    );
  }

  if (user.restaurant_id == null) {
    return (
      <main className="container">
        <section className="authCard">
          <p className="eyebrow">Onboarding</p>
          <h1>Add Your Restaurant</h1>
          <p className="muted">
            Your account is ready. Add one restaurant to continue.
          </p>
          {error && <p className="error">{error}</p>}
          <form className="authForm" onSubmit={createMyRestaurant}>
            <input
              type="text"
              placeholder="Restaurant name"
              value={restaurantName}
              onChange={(e) => setRestaurantName(e.target.value)}
              required
            />
            <input
              type="text"
              placeholder="Google Maps URL (optional)"
              value={restaurantGooglePlaceId}
              onChange={(e) => setRestaurantGooglePlaceId(e.target.value)}
            />
            <div className="actions">
              <button className="btnPrimary" type="submit" disabled={loading}>
                {loading ? "Saving..." : "Save Restaurant"}
              </button>
              <button className="btnGhost" type="button" onClick={logout}>
                Logout
              </button>
            </div>
          </form>
        </section>
      </main>
    );
  }

  return (
    <main className="container">
      <section className="header glassPanel">
        <div>
          <p className="eyebrow">Dashboard</p>
          <h1>ServiceLoop Tickets</h1>
          <p className="muted">
            {user.email} | Restaurant #{user.restaurant_id}
          </p>
        </div>
        <div className="actions headerActions">
          <button
            className="btnPrimary"
            onClick={syncReviews}
            disabled={syncing || loading}
          >
            {syncing ? "Syncing..." : "Sync Reviews"}
          </button>
          <button className="btnGhost" onClick={() => loadTickets()} disabled={loading}>
            {loading ? "Loading..." : "Refresh"}
          </button>
          <button className="btnGhost" onClick={logout}>
            Logout
          </button>
        </div>
      </section>

      <section className="syncRow glassPanel">
        <input
          type="text"
          placeholder="Google Maps place URL (optional if saved in DB)"
          value={syncUrl}
          onChange={(e) => setSyncUrl(e.target.value)}
        />
      </section>

      {error && <p className="error">{error}</p>}
      {syncMessage && <p className="success">{syncMessage}</p>}

      <section className="statsRow">
        <article className="statCard">
          <p className="statLabel">Total Tickets</p>
          <p className="statValue">{sortedTickets.length}</p>
        </article>
        <article className="statCard">
          <p className="statLabel">Critical</p>
          <p className="statValue">
            {sortedTickets.filter((t) => t.urgency === "critical").length}
          </p>
        </article>
        <article className="statCard">
          <p className="statLabel">Resolved</p>
          <p className="statValue">
            {sortedTickets.filter((t) => t.status === "resolved").length}
          </p>
        </article>
      </section>

      <div className="tableWrap glassPanel">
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
                <td colSpan="7">No tickets yet for your restaurant.</td>
              </tr>
            )}
            {sortedTickets.map((ticket, idx) => (
              <tr key={ticket.id} style={{ animationDelay: `${idx * 35}ms` }}>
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
                      className="btnGhost"
                      onClick={() => assignTicket(ticket.id)}
                      disabled={busyTicketId === ticket.id}
                    >
                      Assign
                    </button>
                    <button
                      className="btnPrimary"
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
