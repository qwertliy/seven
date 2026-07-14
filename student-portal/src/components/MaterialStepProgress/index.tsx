import { View } from "@tarojs/components";

type MaterialStepProgressProps = {
  total: number;
  current: number;
};

/** Render compact material step progress bars. */
function MaterialStepProgress({ total, current }: MaterialStepProgressProps) {
  return (
    <View className="progress-bars" style={{ "--step-count": Math.max(total, 1) } as React.CSSProperties}>
      {Array.from({ length: Math.max(total, 1) }).map((_, index) => (
        <View key={index} className={index <= current ? "active" : ""} />
      ))}
    </View>
  );
}

export default MaterialStepProgress;
