import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  LayoutDashboard, Users, ClipboardCheck, CalendarDays, Award, Inbox, LogOut, Menu, X,
  FileText, Medal, Star, HandHeart,
} from "lucide-react";
import { Logo } from "@/components/Logo";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";

const NAV = [
  { to: "/dashboard", label: "Painel", icon: LayoutDashboard, testid: "nav-dashboard" },
  { to: "/grupos", label: "Grupos & Líderes", icon: Users, testid: "nav-grupos" },
  { to: "/frequencia", label: "Frequência", icon: ClipboardCheck, testid: "nav-frequencia" },
  { to: "/oracoes", label: "Pedidos de Oração", icon: HandHeart, testid: "nav-oracoes" },
  { to: "/calendario", label: "Calendário", icon: CalendarDays, testid: "nav-calendario" },
  { to: "/relatorios", label: "Relatório Pastoral", icon: FileText, testid: "nav-relatorios" },
  { to: "/certificados", label: "Certificados", icon: Medal, testid: "nav-certificados" },
  { to: "/pesquisas", label: "Pesquisas", icon: Star, testid: "nav-pesquisas" },
  { to: "/celebracao", label: "Celebração", icon: Award, testid: "nav-celebracao" },
  { to: "/contatos", label: "Contatos", icon: Inbox, testid: "nav-contatos" },
];

const ROLE_LABEL = { coordenador: "Coordenador", lider: "Líder de PGD", membro: "Membro" };

export default function Layout({ children }) {
  const { user, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  const SidebarInner = (
    <div className="flex flex-col h-full">
      <div className="px-5 py-6 border-b border-border">
        <Logo />
      </div>
      <nav className="flex-1 px-3 py-5 space-y-1">
        {NAV.map(({ to, label, icon: Icon, testid }) => {
          const active = location.pathname === to;
          return (
            <Link
              key={to}
              to={to}
              data-testid={testid}
              onClick={() => setOpen(false)}
              className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                active
                  ? "bg-primary text-primary-foreground shadow-sm"
                  : "text-muted-foreground hover:bg-secondary hover:text-foreground"
              }`}
            >
              <Icon className="h-[18px] w-[18px]" />
              {label}
            </Link>
          );
        })}
      </nav>
      <div className="px-4 py-4 border-t border-border">
        <div className="flex items-center gap-3 mb-3">
          <div className="h-9 w-9 rounded-full bg-gradient-to-br from-accent to-primary flex items-center justify-center text-sm font-bold text-white">
            {user?.name?.charAt(0)?.toUpperCase()}
          </div>
          <div className="min-w-0">
            <div className="text-sm font-semibold truncate" data-testid="sidebar-user-name">{user?.name}</div>
            <div className="text-[11px] text-muted-foreground">{ROLE_LABEL[user?.role] || user?.role}</div>
          </div>
        </div>
        <Button
          variant="outline"
          size="sm"
          className="w-full justify-start gap-2"
          onClick={handleLogout}
          data-testid="logout-button"
        >
          <LogOut className="h-4 w-4" /> Sair
        </Button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-background grain">
      {/* Desktop sidebar */}
      <aside className="hidden lg:flex fixed inset-y-0 left-0 w-64 border-r border-border bg-card/60 backdrop-blur-md flex-col z-30">
        {SidebarInner}
      </aside>

      {/* Mobile top bar */}
      <div className="lg:hidden sticky top-0 z-40 flex items-center justify-between px-4 py-3 border-b border-border bg-card/80 backdrop-blur-md">
        <Logo compact />
        <button onClick={() => setOpen(true)} data-testid="mobile-menu-button" className="p-2">
          <Menu className="h-6 w-6" />
        </button>
      </div>

      {/* Mobile drawer */}
      {open && (
        <div className="lg:hidden fixed inset-0 z-50">
          <div className="absolute inset-0 bg-black/60" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-72 bg-card border-r border-border">
            <button onClick={() => setOpen(false)} className="absolute top-4 right-4 p-1">
              <X className="h-5 w-5" />
            </button>
            {SidebarInner}
          </div>
        </div>
      )}

      <main className="lg:pl-64">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">{children}</div>
      </main>
    </div>
  );
}
