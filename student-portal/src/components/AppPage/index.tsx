import { ChevronLeft } from "lucide-react";
import { useNavigate } from "react-router-dom";

type AppPageProps = {
  children: React.ReactNode;
  className?: string;
  showBack?: boolean;
};

function AppPage({ children, className = "", showBack = true }: AppPageProps) {
  const navigate = useNavigate();
  return (
    <div className={`app-shell ${className}`}>
      <main className="phone-frame">
        {showBack ? (
          <div className="page-pad" style={{ paddingBottom: 0 }}>
            <button className="icon-button" type="button" onClick={() => navigate(-1)} aria-label="返回">
              <ChevronLeft size={30} strokeWidth={2.2} />
            </button>
          </div>
        ) : null}
        {children}
      </main>
    </div>
  );
}

export default AppPage;
