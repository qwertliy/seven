import PrototypeTabs, { type PrototypeTabItem } from "@/components/PrototypeTabs";

export type ApprovalBizTabItem = PrototypeTabItem;

type ApprovalBizTabsProps = {
  activeKey: string;
  items: ApprovalBizTabItem[];
  onChange: (key: string) => void;
};

/**
 * Render one approval business-type tab bar with optional counters.
 */
function ApprovalBizTabs({ activeKey, items, onChange }: ApprovalBizTabsProps) {
  return <PrototypeTabs activeKey={activeKey} items={items} onChange={onChange} />;
}

export default ApprovalBizTabs;
