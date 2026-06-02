import type { ReactNode } from "react";
import { Badge, Tabs } from "antd";
import "./index.css";

export type PrototypeTabItem = {
  key: string;
  label: ReactNode;
  count?: number;
  countColor?: string;
};

type PrototypeTabsProps = {
  activeKey: string;
  items: PrototypeTabItem[];
  onChange: (key: string) => void;
  className?: string;
};

function resolveClassName(className?: string) {
  return ["prototype-tab-strip", className].filter(Boolean).join(" ");
}

/**
 * Render one shared horizontal tab strip with project styling.
 */
function PrototypeTabs({ activeKey, items, onChange, className }: PrototypeTabsProps) {
  return (
    <div className={resolveClassName(className)}>
      <Tabs
        activeKey={activeKey}
        onChange={onChange}
        items={items.map((item) => ({
          key: item.key,
          label: (
            <span className="inline-flex items-center gap-2">
              <span>{item.label}</span>
              {typeof item.count === "number" ? (
                <Badge
                  count={item.count}
                  size="small"
                  overflowCount={9999}
                  showZero
                  style={
                    item.countColor
                      ? { backgroundColor: item.countColor }
                      : undefined
                  }
                />
              ) : null}
            </span>
          ),
        }))}
      />
    </div>
  );
}

export default PrototypeTabs;
