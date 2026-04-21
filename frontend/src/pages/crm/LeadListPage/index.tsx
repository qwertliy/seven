import { type Key, useMemo, useState } from "react";
import {
  Button,
  Input,
  Space,
  Table,
  Tabs,
  type TableColumnsType,
} from "antd";
import PageHeader from "@/components/PageHeader";
import StatusTag from "@/components/StatusTag";
import "@/styles/common.css";
import "./index.css";
import Select from "@/components/Select";

type LeadRecord = {
  id: string;
  name: string;
  phone: string;
  source: string;
  intentionCertificate: string;
  intentionLevel: string;
  followStatus: string;
  owner: string;
  createdAt: string;
  nextFollowUp: string;
};

const channelTabs = ["全部", "抖音", "小红书", "视频号", "微信", "转介绍", "线下"];

const leadData: LeadRecord[] = [
  {
    id: "X20260329001",
    name: "张三",
    phone: "138****5678",
    source: "抖音",
    intentionCertificate: "消操、注安",
    intentionLevel: "高意向",
    followStatus: "跟进中",
    owner: "王小明",
    createdAt: "2026-03-29 10:30",
    nextFollowUp: "2026-03-30 10:00",
  },
  {
    id: "X20260329002",
    name: "李四",
    phone: "139****1234",
    source: "微信",
    intentionCertificate: "一消",
    intentionLevel: "中意向",
    followStatus: "待首次联系",
    owner: "李丽",
    createdAt: "2026-03-29 11:20",
    nextFollowUp: "2026-03-30 14:00",
  },
  {
    id: "X20260329003",
    name: "王五",
    phone: "137****9876",
    source: "视频号",
    intentionCertificate: "应急救援员",
    intentionLevel: "低意向",
    followStatus: "跟进中",
    owner: "张伟",
    createdAt: "2026-03-29 14:45",
    nextFollowUp: "2026-03-31 09:30",
  },
];

const intentionVariantMap = {
  高意向: "warning",
  中意向: "info",
  低意向: "danger",
} as const;

const followStatusVariantMap = {
  跟进中: "success",
  待首次联系: "warning",
  已成交: "info",
} as const;

function LeadListPage() {
  const [keyword, setKeyword] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [intentionFilter, setIntentionFilter] = useState("");
  const [followStatusFilter, setFollowStatusFilter] = useState("");
  const [ownerFilter, setOwnerFilter] = useState("");
  const [activeTab, setActiveTab] = useState("全部");
  const [page, setPage] = useState(1);
  const [selectedRowKeys, setSelectedRowKeys] = useState<Key[]>([]);

  const filteredLeads = useMemo(() => {
    const matcher = keyword.trim();

    return leadData.filter((item) => {
      if (
        matcher &&
        !item.id.includes(matcher) &&
        !item.name.includes(matcher) &&
        !item.phone.includes(matcher)
      ) {
        return false;
      }
      if (activeTab !== "全部" && item.source !== activeTab) return false;
      if (sourceFilter && item.source !== sourceFilter) return false;
      if (intentionFilter && item.intentionLevel !== intentionFilter) return false;
      if (followStatusFilter && item.followStatus !== followStatusFilter) {
        return false;
      }
      if (ownerFilter && item.owner !== ownerFilter) return false;
      return true;
    });
  }, [
    activeTab,
    followStatusFilter,
    intentionFilter,
    keyword,
    ownerFilter,
    sourceFilter,
  ]);

  const columns: TableColumnsType<LeadRecord> = [
    {
      title: "线索ID",
      dataIndex: "id",
      width: 140,
      fixed: "left",
    },
    {
      title: "客户姓名",
      dataIndex: "name",
      width: 120,
      render: (value: string) => <span className="prototype-link">{value}</span>,
    },
    {
      title: "联系电话",
      dataIndex: "phone",
      width: 130,
    },
    {
      title: "来源渠道",
      dataIndex: "source",
      width: 120,
      render: (value: string) => <StatusTag variant="info" label={value} />,
    },
    {
      title: "意向证书",
      dataIndex: "intentionCertificate",
      width: 180,
    },
    {
      title: "意向度",
      dataIndex: "intentionLevel",
      width: 120,
      render: (value: LeadRecord["intentionLevel"]) => (
        <StatusTag
          variant={intentionVariantMap[value] ?? "info"}
          label={value}
        />
      ),
    },
    {
      title: "跟进状态",
      dataIndex: "followStatus",
      width: 130,
      render: (value: LeadRecord["followStatus"]) => (
        <StatusTag
          variant={followStatusVariantMap[value] ?? "info"}
          label={value}
        />
      ),
    },
    {
      title: "归属销售",
      dataIndex: "owner",
      width: 120,
    },
    {
      title: "创建时间",
      dataIndex: "createdAt",
      width: 170,
    },
    {
      title: "下次跟进",
      dataIndex: "nextFollowUp",
      width: 170,
    },
    {
      title: "操作",
      key: "actions",
      width: 140,
      fixed: "right",
      render: () => (
        <div className="prototype-table-actions">
          <Button size="small" type="primary">
            跟进
          </Button>
          <Button size="small" color="default" variant="filled">
            详情
          </Button>
        </div>
      ),
    },
  ];

  const resetFilters = () => {
    setKeyword("");
    setSourceFilter("");
    setIntentionFilter("");
    setFollowStatusFilter("");
    setOwnerFilter("");
    setActiveTab("全部");
    setPage(1);
    setSelectedRowKeys([]);
  };

  return (
    <div className="prototype-page-shell">
      <PageHeader
        title="线索列表"
        actions={
          <Space size={8} wrap>
            <Button icon={<i className="bi bi-download" />}>
              导出
            </Button>
            <Button type="primary" icon={<i className="bi bi-plus-lg" />}>
              新增线索
            </Button>
          </Space>
        }
      />

      <div className="prototype-stats-row">
        {[
          ["1,256", "全部线索"],
          ["156", "今日新增"],
          ["86", "待跟进"],
          ["234", "公海池"],
        ].map(([value, label]) => (
          <div key={label} className="prototype-stat-card">
            <div className="prototype-stat-value">{value}</div>
            <div className="prototype-stat-label">{label}</div>
          </div>
        ))}
      </div>

      <div className="prototype-tab-strip prototype-card">
        <Tabs
          activeKey={activeTab}
          onChange={(key) => {
            setActiveTab(key);
            setPage(1);
          }}
          items={channelTabs.map((item) => ({
            key: item,
            label: item,
          }))}
        />
      </div>

      <div className="prototype-filter-card">
        <div className="row g-3 align-items-end">
          <div className="col-md-6 col-xl-3">
            <label className="prototype-filter-label">关键词</label>
            <Input
              placeholder="姓名 / 电话 / 线索ID"
              allowClear
              value={keyword}
              onChange={(event) => {
                setKeyword(event.target.value);
                setPage(1);
              }}
            />
          </div>
          <div className="col-md-6 col-xl-2">
            <label className="prototype-filter-label">来源渠道</label>
            <Select
              placeholder="全部渠道"
              allowClear
              value={sourceFilter || undefined}
              onChange={(value) => {
                setSourceFilter(value ?? "");
                setPage(1);
              }}
              options={channelTabs
                .filter((item) => item !== "全部")
                .map((item) => ({ value: item, label: item }))}
            />
          </div>
          <div className="col-md-6 col-xl-2">
            <label className="prototype-filter-label">意向度</label>
            <Select
              placeholder="全部意向"
              allowClear
              value={intentionFilter || undefined}
              onChange={(value) => {
                setIntentionFilter(value ?? "");
                setPage(1);
              }}
              options={["高意向", "中意向", "低意向"].map((item) => ({
                value: item,
                label: item,
              }))}
            />
          </div>
          <div className="col-md-6 col-xl-2">
            <label className="prototype-filter-label">跟进状态</label>
            <Select
              placeholder="全部状态"
              allowClear
              value={followStatusFilter || undefined}
              onChange={(value) => {
                setFollowStatusFilter(value ?? "");
                setPage(1);
              }}
              options={["跟进中", "待首次联系"].map((item) => ({
                value: item,
                label: item,
              }))}
            />
          </div>
          <div className="col-md-6 col-xl-2">
            <label className="prototype-filter-label">归属销售</label>
            <Select
              placeholder="全部销售"
              allowClear
              value={ownerFilter || undefined}
              onChange={(value) => {
                setOwnerFilter(value ?? "");
                setPage(1);
              }}
              options={["王小明", "李丽", "张伟"].map((item) => ({
                value: item,
                label: item,
              }))}
            />
          </div>
          <div className="col-md-12">
            <label className="prototype-filter-label">操作</label>
            <Space.Compact block>
              <Button type="primary" onClick={() => setPage(1)}>
                查询
              </Button>
              <Button onClick={resetFilters}>重置</Button>
            </Space.Compact>
          </div>
        </div>
      </div>

      <div className="prototype-table-card">
        <Table<LeadRecord>
          className="prototype-ant-table"
          rowKey="id"
          columns={columns}
          dataSource={filteredLeads}
          rowSelection={{
            selectedRowKeys,
            onChange: (nextSelectedRowKeys) =>
              setSelectedRowKeys(nextSelectedRowKeys),
          }}
          scroll={{ x: 1520 }}
          pagination={{
            current: page,
            pageSize: 20,
            total: filteredLeads.length,
            showSizeChanger: false,
            showTotal: (total, range) =>
              `第 ${range[0]}-${range[1]} 条，共 ${total} 条记录`,
            onChange: (nextPage) => setPage(nextPage),
          }}
          locale={{ emptyText: "暂无符合条件的线索" }}
        />
      </div>
    </div>
  );
}

export default LeadListPage;
