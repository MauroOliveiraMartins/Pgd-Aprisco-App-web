import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { Logo } from "@/components/Logo";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { ArrowLeft } from "lucide-react";
import { toast } from "sonner";

export default function Login() {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);

  const [lEmail, setLEmail] = useState("coordenador@apriscozn.com");
  const [lPass, setLPass] = useState("Aprisco@2026");

  const [rName, setRName] = useState("");
  const [rEmail, setREmail] = useState("");
  const [rPass, setRPass] = useState("");

  const doLogin = async (e) => {
    e.preventDefault();
    setLoading(true);
    const res = await login(lEmail.trim(), lPass);
    setLoading(false);
    if (res.ok) {
      toast.success("Bem-vindo de volta!");
      navigate("/dashboard");
    } else toast.error(res.error);
  };

  const doRegister = async (e) => {
    e.preventDefault();
    setLoading(true);
    const res = await register({ name: rName.trim(), email: rEmail.trim(), password: rPass, role: "membro" });
    setLoading(false);
    if (res.ok) {
      toast.success("Conta criada!");
      navigate("/dashboard");
    } else toast.error(res.error);
  };

  return (
    <div className="min-h-screen grid lg:grid-cols-2 bg-background">
      {/* Left brand panel */}
      <div className="relative hidden lg:flex flex-col justify-between p-12 overflow-hidden bg-[#0B0F17]">
        <div
          className="absolute inset-0 opacity-30"
          style={{
            backgroundImage:
              "url(https://images.unsplash.com/photo-1653133672754-82025e7e9074?crop=entropy&cs=srgb&fm=jpg&q=85)",
            backgroundSize: "cover",
            backgroundPosition: "center",
          }}
        />
        <div className="absolute inset-0 bg-gradient-to-t from-[#0B0F17] via-[#0B0F17]/70 to-transparent" />
        <div className="relative z-10">
          <Logo />
        </div>
        <div className="relative z-10 max-w-md">
          <h1 className="font-display text-4xl font-bold text-white leading-tight">
            Pequenos Grupos de <span className="text-accent">Discipulado</span>
          </h1>
          <p className="mt-4 text-slate-300 leading-relaxed">
            Organização, acompanhamento e resultados sustentáveis para a jornada de discipulado da Zona Norte.
          </p>
        </div>
        <div className="relative z-10 text-xs text-slate-500">© Aprisco Church — Zona Norte</div>
      </div>

      {/* Right form */}
      <div className="flex flex-col justify-center px-6 sm:px-12 py-12">
        <div className="w-full max-w-md mx-auto">
          <Link to="/" className="inline-flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground mb-8">
            <ArrowLeft className="h-4 w-4" /> Voltar ao início
          </Link>
          <div className="lg:hidden mb-8">
            <Logo />
          </div>
          <h2 className="font-display text-3xl font-bold mb-1">Área de Gestão</h2>
          <p className="text-muted-foreground mb-8">Acesse a plataforma dos PGDs.</p>

          <Tabs defaultValue="login">
            <TabsList className="grid grid-cols-2 w-full mb-6">
              <TabsTrigger value="login" data-testid="tab-login">Entrar</TabsTrigger>
              <TabsTrigger value="register" data-testid="tab-register">Criar conta</TabsTrigger>
            </TabsList>

            <TabsContent value="login">
              <form onSubmit={doLogin} className="space-y-4">
                <div>
                  <Label htmlFor="le">E-mail</Label>
                  <Input id="le" type="email" value={lEmail} onChange={(e) => setLEmail(e.target.value)}
                    data-testid="login-email-input" required className="mt-1.5" />
                </div>
                <div>
                  <Label htmlFor="lp">Senha</Label>
                  <Input id="lp" type="password" value={lPass} onChange={(e) => setLPass(e.target.value)}
                    data-testid="login-password-input" required className="mt-1.5" />
                </div>
                <Button type="submit" className="w-full" disabled={loading} data-testid="login-submit-button">
                  {loading ? "Entrando…" : "Entrar"}
                </Button>
              </form>
            </TabsContent>

            <TabsContent value="register">
              <form onSubmit={doRegister} className="space-y-4">
                <div>
                  <Label htmlFor="rn">Nome completo</Label>
                  <Input id="rn" value={rName} onChange={(e) => setRName(e.target.value)}
                    data-testid="register-name-input" required className="mt-1.5" />
                </div>
                <div>
                  <Label htmlFor="re">E-mail</Label>
                  <Input id="re" type="email" value={rEmail} onChange={(e) => setREmail(e.target.value)}
                    data-testid="register-email-input" required className="mt-1.5" />
                </div>
                <div>
                  <Label htmlFor="rp">Senha</Label>
                  <Input id="rp" type="password" value={rPass} onChange={(e) => setRPass(e.target.value)}
                    data-testid="register-password-input" required className="mt-1.5" minLength={6} />
                </div>
                <Button type="submit" className="w-full" disabled={loading} data-testid="register-submit-button">
                  {loading ? "Criando…" : "Criar conta"}
                </Button>
              </form>
            </TabsContent>
          </Tabs>
        </div>
      </div>
    </div>
  );
}
