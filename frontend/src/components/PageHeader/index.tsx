import { type ReactNode } from "react";
import "./index.css";

type PageHeaderProps = {
  title: ReactNode;
  actions?: ReactNode;
};

function PageHeader({ title, actions }: PageHeaderProps) {
  return (
    <div className="prototype-page-header">
      <div className="prototype-page-title">{title}</div>
      {actions ? <div className="prototype-page-actions">{actions}</div> : null}
    </div>
  );
}

export default PageHeader;
