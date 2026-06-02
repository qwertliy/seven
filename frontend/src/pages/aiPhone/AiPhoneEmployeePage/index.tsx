import { useEffect, useMemo, useState } from "react";
import {
  Avatar,
  Button,
  Descriptions,
  Input,
  Modal,
  Space,
  message,
  type TableColumnsType,
} from "antd";
import {
  fetchAiPhoneEmployees,
  type AiPhoneEmployeeItem,
} from "@/api/aiPhone";
import DataTable from "@/components/DataTable";
import PageHeader from "@/components/PageHeader";
import StatusTag from "@/components/StatusTag";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

const userStatusLabelMap: Record<string, string> = {
  ACTIVE: "启用",
  DISABLED: "禁用",
};

function displayText(value?: string | number | null) {
  return value === undefined || value === null || value === "" ? "-" : String(value);
}

function renderEmployeeStatus(record: AiPhoneEmployeeItem) {
  const statusText = record.statusText || "未知";
  const status = Number(record.status);
  if (status === 1 || statusText === "正常") {
    return <StatusTag variant="success" label="正常" />;
  }
  if (status === 2 || statusText === "停用") {
    return <StatusTag variant="warning" label="停用" />;
  }
  if (status === 3 || statusText === "冻结") {
    return <StatusTag variant="danger" label="冻结" />;
  }
  return <StatusTag variant="info" label={statusText} />;
}

function renderUserStatus(value?: string) {
  if (value === "ACTIVE") {
    return <StatusTag variant="success" label="启用" />;
  }
  if (value === "DISABLED") {
    return <StatusTag variant="warning" label="禁用" />;
  }
  return <StatusTag variant="info" label={userStatusLabelMap[value || ""] || "未知"} />;
}

function renderBindStatus(value?: string) {
  if (value === "BOUND") {
    return <StatusTag variant="success" label="已绑定" />;
  }
  return <StatusTag variant="warning" label="未绑定" />;
}

function LocalUserDetailModal({
  user,
  onClose,
}: {
  user: NonNullable<AiPhoneEmployeeItem["localUser"]>;
  onClose: () => void;
}) {
  return (
    <Modal
      open
      title={`本地用户详情 — ${user.realName}`}
      onCancel={onClose}
      width={760}
      footer={
        <div className="d-flex gap-2 justify-content-end">
          <Button onClick={onClose}>关闭</Button>
        </div>
      }
    >
      <div className="d-flex align-items-center gap-3 mb-3">
        <Avatar src={user.avatar} size={48}>
          {user.realName?.slice(0, 1)}
        </Avatar>
        <div>
          <div className="fw-semibold">{user.realName}</div>
          <div className="text-muted small">{user.username}</div>
        </div>
      </div>
      <Descriptions column={1} bordered size="middle">
        <Descriptions.Item label="用户ID">{user.id}</Descriptions.Item>
        <Descriptions.Item label="账号">{displayText(user.username)}</Descriptions.Item>
        <Descriptions.Item label="姓名">{displayText(user.realName)}</Descriptions.Item>
        <Descriptions.Item label="手机号">{displayText(user.phone)}</Descriptions.Item>
        <Descriptions.Item label="邮箱">{displayText(user.email)}</Descriptions.Item>
        <Descriptions.Item label="所属公司">{displayText(user.companyName)}</Descriptions.Item>
        <Descriptions.Item label="所属部门">{displayText(user.departmentName)}</Descriptions.Item>
        <Descriptions.Item label="岗位">{displayText(user.postName)}</Descriptions.Item>
        <Descriptions.Item label="状态">{renderUserStatus(user.status)}</Descriptions.Item>
        <Descriptions.Item label="令牌版本">{displayText(user.tokenVersion)}</Descriptions.Item>
        <Descriptions.Item label="最后登录">
          {user.lastLoginAt ? formatDateTime(user.lastLoginAt) : "-"}
        </Descriptions.Item>
      </Descriptions>
    </Modal>
  );
}

function AiPhoneEmployeePage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<AiPhoneEmployeeItem[]>([]);
  const [keyword, setKeyword] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [queryKey, setQueryKey] = useState(0);
  const [selectedLocalUser, setSelectedLocalUser] = useState<
    NonNullable<AiPhoneEmployeeItem["localUser"]> | null
  >(null);

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchAiPhoneEmployees({
        keyword: keyword.trim() || undefined,
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载AI手机员工失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const columns: TableColumnsType<AiPhoneEmployeeItem> = useMemo(
    () => [
      {
        title: "员工姓名",
        dataIndex: "employeeName",
        width: 140,
        render: (value: string | undefined, record) =>
          record.localUser ? (
            <Button
              type="link"
              size="small"
              className="p-0"
              onClick={() => setSelectedLocalUser(record.localUser!)}
            >
              {displayText(value)}
            </Button>
          ) : (
            <Space size={6}>
              <span>{displayText(value)}</span>
              <StatusTag variant="warning" label="未绑定" />
            </Space>
          ),
      },
      {
        title: "员工ID",
        dataIndex: "employeeId",
        width: 140,
        render: (value: string | number | undefined) => displayText(value),
      },
      {
        title: "APP账号",
        dataIndex: "appAccount",
        width: 180,
        render: (value: string | undefined) => displayText(value),
      },
      {
        title: "APP昵称",
        dataIndex: "appNickName",
        width: 140,
        render: (value: string | undefined) => displayText(value),
      },
        {
          title: "手机号",
          dataIndex: "mobile",
          width: 140,
          render: (value: string | undefined) => displayText(value),
        },
        {
          title: "绑定状态",
          dataIndex: "bindStatus",
          width: 110,
          render: (value: string | undefined) => renderBindStatus(value),
        },
        {
          title: "部门",
          dataIndex: "department",
          width: 180,
          render: (value: string | undefined) => displayText(value),
        },
      {
        title: "职务",
        dataIndex: "position",
        width: 180,
        render: (value: string | undefined) => displayText(value),
      },
      {
        title: "状态",
        dataIndex: "status",
        width: 110,
        render: (_value: string | number | undefined, record) => renderEmployeeStatus(record),
      },
    ],
    []
  );

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="AI手机员工"
        actions={
          <Space wrap>
            <Input.Search
              allowClear
              placeholder="搜索姓名、手机号、账号"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              onSearch={() => {
                setPage(1);
                setQueryKey((value) => value + 1);
              }}
              style={{ width: 260 }}
            />
          <Button
            onClick={() => {
              setKeyword("");
              setPage(1);
              setQueryKey((value) => value + 1);
            }}
          >
            重置
          </Button>
        </Space>
        }
      />

      <DataTable<AiPhoneEmployeeItem>
        rowKey={(record) => String(record.employeeId ?? record.mobile ?? record.appAccount ?? "")}
        columns={columns}
        dataSource={items}
        loading={loading}
        pagination={{
          current: page,
          pageSize,
          total,
          showSizeChanger: true,
          showTotal: (value) => `共 ${value} 条`,
          onChange: (nextPage, nextPageSize) => {
            setPage(nextPage);
            setPageSize(nextPageSize);
          },
        }}
      />
      {selectedLocalUser ? (
        <LocalUserDetailModal
          user={selectedLocalUser}
          onClose={() => setSelectedLocalUser(null)}
        />
      ) : null}
    </div>
  );
}

export default AiPhoneEmployeePage;
