import { Tabs } from "antd";
import { Clock3, Link2, Tags, UserRound, UsersRound } from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";

const tabItems = [
  {
    key: "/ai-phone/customer-fields",
    label: "客户资料管理",
    icon: <UserRound size={15} />,
  },
  {
    key: "/ai-phone/customer-lifecycle",
    label: "客户生命周期管理",
    icon: <Clock3 size={15} />,
  },
  {
    key: "/ai-phone/customer-groups",
    label: "客户分组管理",
    icon: <UsersRound size={15} />,
  },
  {
    key: "/ai-phone/customer-channels",
    label: "渠道管理",
    icon: <Link2 size={15} />,
  },
  {
    key: "/ai-phone/customer-tags",
    label: "标签管理",
    icon: <Tags size={15} />,
  },
];

/** AI客户配置页签导航。 */
export default function AiPhoneCustomerConfigTabs() {
  const navigate = useNavigate();
  const location = useLocation();
  const activeKey = tabItems.some((item) => item.key === location.pathname)
    ? location.pathname
    : "/ai-phone/customer-fields";

  return (
    <Tabs
      activeKey={activeKey}
      items={tabItems.map((item) => ({
        key: item.key,
        label: (
          <span className="inline-flex items-center gap-1.5">
            {item.icon}
            {item.label}
          </span>
        ),
      }))}
      onChange={(key) => navigate(key)}
    />
  );
}
