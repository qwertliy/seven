import { ChevronLeft } from "lucide-react";
import { useNavigate } from "react-router-dom";

type AppPageProps = {
  children: React.ReactNode;
  className?: string;
  showBack?: boolean;
  title?: string;
};

function AppPage({ children, className = "", showBack = true, title }: AppPageProps) {
  const navigate = useNavigate();
  return (
    <div className={`app-shell ${className}`}>
      <main className="phone-frame">
        {showBack ? (
          <header className="mobile-nav">
            <button className="icon-button" type="button" onClick={() => navigate(-1)} aria-label="返回">
              <ChevronLeft size={24} strokeWidth={2.2} />
            </button>
            {title ? <strong>{title}</strong> : null}
            <span aria-hidden="true" />
          </header>
        ) : null}
        {children}
      </main>
    </div>
  );
}

export default AppPage;
