type MaterialStepProgressProps = {
  total: number;
  current: number;
};

function MaterialStepProgress({ total, current }: MaterialStepProgressProps) {
  return (
    <div className="progress-bars" style={{ "--step-count": Math.max(total, 1) } as React.CSSProperties}>
      {Array.from({ length: Math.max(total, 1) }).map((_, index) => (
        <span key={index} className={index <= current ? "active" : ""} />
      ))}
    </div>
  );
}

export default MaterialStepProgress;
