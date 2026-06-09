import { Navigate, Route, Routes } from "react-router-dom";
import LoginPage from "@/pages/Login";
import MaterialProfilePage from "@/pages/MaterialProfile";
import MaterialSuccessPage from "@/pages/MaterialSuccess";
import { isLoggedIn } from "@/stores/authStore";

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  if (!isLoggedIn()) {
    return <Navigate to="/login" replace />;
  }
  return children;
}

function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/profile/materials"
        element={
          <ProtectedRoute>
            <MaterialProfilePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/profile/success"
        element={
          <ProtectedRoute>
            <MaterialSuccessPage />
          </ProtectedRoute>
        }
      />
      <Route path="*" element={<Navigate to={isLoggedIn() ? "/profile/materials" : "/login"} replace />} />
    </Routes>
  );
}

export default App;
