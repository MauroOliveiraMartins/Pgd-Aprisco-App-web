import "@/App.css";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { Toaster } from "sonner";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import Landing from "@/pages/Landing";
import Login from "@/pages/Login";
import Layout from "@/components/Layout";
import Dashboard from "@/pages/Dashboard";
import Groups from "@/pages/Groups";
import Attendance from "@/pages/Attendance";
import CalendarPage from "@/pages/CalendarPage";
import Celebration from "@/pages/Celebration";
import Contacts from "@/pages/Contacts";
import Reports from "@/pages/Reports";
import Certificates from "@/pages/Certificates";
import Surveys from "@/pages/Surveys";
import SurveyForm from "@/pages/SurveyForm";
import PrayerWall from "@/pages/PrayerWall";
import Prayers from "@/pages/Prayers";

function Protected({ children }) {
  const { user } = useAuth();
  if (user === null)
    return (
      <div className="min-h-screen flex items-center justify-center bg-background text-muted-foreground">
        Carregando…
      </div>
    );
  if (user === false) return <Navigate to="/login" replace />;
  return <Layout>{children}</Layout>;
}

function App() {
  return (
    <div className="App">
      <AuthProvider>
        <BrowserRouter>
          <Toaster position="bottom-right" richColors />
          <Routes>
            <Route path="/" element={<Landing />} />
            <Route path="/login" element={<Login />} />
            <Route path="/pesquisa" element={<SurveyForm />} />
            <Route path="/oracao" element={<PrayerWall />} />
            <Route path="/dashboard" element={<Protected><Dashboard /></Protected>} />
            <Route path="/grupos" element={<Protected><Groups /></Protected>} />
            <Route path="/frequencia" element={<Protected><Attendance /></Protected>} />
            <Route path="/calendario" element={<Protected><CalendarPage /></Protected>} />
            <Route path="/relatorios" element={<Protected><Reports /></Protected>} />
            <Route path="/certificados" element={<Protected><Certificates /></Protected>} />
            <Route path="/pesquisas" element={<Protected><Surveys /></Protected>} />
            <Route path="/oracoes" element={<Protected><Prayers /></Protected>} />
            <Route path="/celebracao" element={<Protected><Celebration /></Protected>} />
            <Route path="/contatos" element={<Protected><Contacts /></Protected>} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </div>
  );
}

export default App;
