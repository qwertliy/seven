import { Button, Dropdown } from "antd";
import PermissionControl from "@/components/auth/PermissionControl";

type FlowInsertButtonProps = {
  label?: string;
  onSelect: (type: "approval" | "condition" | "cc") => void;
};

/**
 * Render one insertion button for adding a new flow node.
 */
function FlowInsertButton({
  label = "添加节点",
  onSelect,
}: FlowInsertButtonProps) {
  return (
    <PermissionControl permission="approval:definition:update">
      <Dropdown
        trigger={["click"]}
        menu={{
          items: [
            {
              key: "approval",
              label: "审批节点",
              icon: <i className="bi bi-person-check" />,
            },
            {
              key: "condition",
              label: "条件分支",
              icon: <i className="bi bi-diagram-3" />,
            },
            {
              key: "cc",
              label: "抄送节点",
              icon: <i className="bi bi-envelope-paper" />,
            },
          ],
          onClick: ({ key }) => onSelect(key as "approval" | "condition" | "cc"),
        }}
      >
        <Button
          type="text"
          className="!h-auto !rounded-full !border !border-slate-200 !bg-white !px-4 !py-2 !text-slate-600 shadow-sm hover:!border-blue-300 hover:!text-blue-600"
          icon={<i className="bi bi-plus-circle-fill text-blue-500" />}
        >
          {label}
        </Button>
      </Dropdown>
    </PermissionControl>
  );
}

export default FlowInsertButton;
