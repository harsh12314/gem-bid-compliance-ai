import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./context/AuthContext";
import { BidDetailPage } from "./pages/bids/BidDetailPage";
import { DashboardPage } from "./pages/DashboardPage";
import { DocumentViewerPage } from "./pages/documents/DocumentViewerPage";
import { LoginPage } from "./pages/LoginPage";
import { TenderDetailPage } from "./pages/tenders/TenderDetailPage";

function ProtectedRoute({ children }: { children: JSX.Element }) {
  const { user, loading } = useAuth();

  if (loading) {
    return (
      <div style={{ padding: "var(--space-6)", textAlign: "center" }}>
        Loading session...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  return children;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <DashboardPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/tenders/:id"
        element={
          <ProtectedRoute>
            <TenderDetailPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/bids/:id"
        element={
          <ProtectedRoute>
            <BidDetailPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/documents/:id"
        element={
          <ProtectedRoute>
            <DocumentViewerPage />
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
