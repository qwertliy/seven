import "./index.css";

type StatusTagVariant = "info" | "success" | "warning" | "danger";

type StatusTagProps = {
  variant: StatusTagVariant;
  label: string;
};

function StatusTag({ variant, label }: StatusTagProps) {
  return (
    <span className={`prototype-status-tag ${variant}`}>{label}</span>
  );
}

export default StatusTag;
