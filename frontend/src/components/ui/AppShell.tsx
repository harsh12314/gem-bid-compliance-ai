import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { Banner } from "./Banner";
import { Button } from "./Button";
import { ThemeToggle } from "./ThemeToggle";

export function AppShell({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth();
  const [showTop, setShowTop] = useState(false);

  useEffect(() => {
    const onScroll = () => setShowTop(window.scrollY > 400);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const initials = user?.email ? user.email.slice(0, 2).toUpperCase() : "BC";

  return (
    <div>
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>

      <Banner />

      <div className="topbar">
        <span className="topbar-brand">Academic Prototype</span>
        <div className="topbar-actions">
          <span className="topbar-pill" aria-label="Language: English">
            EN
          </span>
          <ThemeToggle />
          {user ? (
            <button type="button" className="topbar-pill" onClick={logout}>
              Sign out
            </button>
          ) : null}
        </div>
      </div>

      <header className="site-header">
        <div className="site-header-inner">
          <Link to="/" className="app-mark-link">
            {/* Neutral shield-check mark (not an official emblem or logo). */}
            <svg
              width="38"
              height="38"
              viewBox="0 0 24 24"
              fill="none"
              stroke="var(--color-action)"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
              <path d="m9 12 2 2 4-4" />
            </svg>
            <div>
              <div className="app-mark-title">Bid Compliance</div>
              <div className="app-mark-subtitle">Verification Workbench</div>
            </div>
          </Link>

          <form
            className="search-form"
            role="search"
            onSubmit={(e) => e.preventDefault()}
            aria-label="Search bids and tenders"
          >
            <div className="search-input-group">
              <input
                type="search"
                placeholder="Search tenders or bids..."
                aria-label="Search query"
              />
              <select aria-label="Search category" defaultValue="all">
                <option value="all">All</option>
                <option value="tenders">Tenders</option>
                <option value="bids">Bids</option>
              </select>
            </div>
            <Button type="submit" size="sm">
              Search
            </Button>
          </form>

          <div className="header-user">
            {user ? (
              <div style={{ textAlign: "right" }}>
                <div style={{ fontSize: "var(--fs-sm)", fontWeight: 600 }}>{user.email}</div>
                <div className="muted-text" style={{ textTransform: "uppercase" }}>
                  {user.role}
                </div>
              </div>
            ) : null}
            <div className="user-avatar" aria-hidden="true">
              {initials}
            </div>
          </div>
        </div>
      </header>

      <main id="main-content" className="main-container">
        {children}
      </main>

      <aside className="floating-actions" aria-label="Quick help">
        <button
          type="button"
          className="floating-pill"
          onClick={() => alert("Academic prototype help: upload synthetic documents only.")}
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            aria-hidden="true"
          >
            <circle cx="12" cy="12" r="10" />
            <path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3" />
            <line x1="12" y1="17" x2="12.01" y2="17" />
          </svg>
          Help
        </button>
        <button
          type="button"
          className="floating-pill"
          onClick={() =>
            alert("Glossary: PAN = tax ID, GSTIN = 15-char GST ID, Udyam = MSME registration.")
          }
        >
          <svg
            width="16"
            height="16"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            aria-hidden="true"
          >
            <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" />
            <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" />
          </svg>
          Glossary
        </button>
      </aside>

      {showTop ? (
        <button
          type="button"
          className="back-to-top"
          aria-label="Back to top"
          onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
        >
          ↑
        </button>
      ) : null}
    </div>
  );
}
