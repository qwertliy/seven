import { useEffect, useState } from "react";
import DataTable from "@/components/DataTable";
import { Button, Input, message, type TableColumnsType } from "antd";
import { Link } from "react-router-dom";
import {
  claimCLead,
  fetchCFieldOptions,
  fetchCLeadPool,
  type CLeadItem,
  type FieldOptionGroups,
} from "@/api/crm";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import StatusTag from "@/components/StatusTag";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";
import {
  dateTimeOrDash,
  enumLabel,
  optionItems,
  textOrDash,
} from "../cCrmShared";

function LeadPoolPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<CLeadItem[]>([]);
  const [fieldOptions, setFieldOptions] = useState<FieldOptionGroups>({});
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [channel, setChannel] = useState<string>();
  const [stage, setStage] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);

  const loadData = async () => {
    setLoading(true);
    try {
      const [options, response] = await Promise.all([
        fetchCFieldOptions(),
        fetchCLeadPool({
          keyword: keyword || undefined,
          channel,
          stage,
          page,
          pageSize,
        }),
      ]);
      setFieldOptions(options);
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载公海池失败"
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const columns: TableColumnsType<CLeadItem> = [
    {
      title: "客户姓名",
      dataIndex: "leadName",
      fixed: "left",
      width: 140,
      render: (value: string, record) => (
        <Link className="prototype-link" to={`/crm/leads/${record.id}`}>
          {value}
        </Link>
      ),
    },
    { title: "联系电话", dataIndex: "phone", width: 140, render: textOrDash },
    {
      title: "渠道",
      width: 130,
      render: (_, record) =>
        enumLabel(fieldOptions, "CLUE_CHANNEL", record.channel),
    },
    {
      title: "阶段",
      width: 120,
      render: (_, record) =>
        enumLabel(fieldOptions, "CLUE_STAGE", record.stage),
    },
    {
      title: "入池方式",
      width: 140,
      render: (_, record) => (
        <StatusTag
          variant="warning"
          label={
            enumLabel(fieldOptions, "ENTRY_POOL_WAY", record.poolMethod) === "-"
              ? "公海"
              : enumLabel(fieldOptions, "ENTRY_POOL_WAY", record.poolMethod)
          }
        />
      ),
    },
    {
      title: "入池时间",
      dataIndex: "lastPoolTime",
      width: 180,
      render: dateTimeOrDash,
    },
    {
      title: "退回原因",
      dataIndex: "returnReason",
      width: 220,
      render: textOrDash,
    },
    { title: "领取次数", dataIndex: "receiveCount", width: 100 },
    {
      title: "操作",
      key: "actions",
      width: 120,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <Link to={`/crm/leads/${record.id}`}>
            <Button size="small">详情</Button>
          </Link>
          <PermissionControl permission="crm:c-lead:claim">
            <Button
              size="small"
              type="primary"
              onClick={async () => {
                await claimCLead(record.id);
                messageApi.success("领取成功");
                setQueryKey((previous) => previous + 1);
              }}
            >
              领取
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];
  const search = () => {
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };
  const resetSearch = () => {
    setKeyword("");
    setChannel(undefined);
    setStage(undefined);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="公海池" />
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              allowClear
              placeholder="姓名 / 电话"
            />
          </div>
          <div>
            <label className="prototype-filter-label">渠道</label>
            <Select
              allowClear
              options={optionItems(fieldOptions, "CLUE_CHANNEL")}
              value={channel}
              onChange={setChannel}
              placeholder="全部渠道"
            />
          </div>
          <div>
            <label className="prototype-filter-label">阶段</label>
            <Select
              allowClear
              options={optionItems(fieldOptions, "CLUE_STAGE")}
              value={stage}
              onChange={setStage}
              placeholder="全部阶段"
            />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={search}>
            查询
          </Button>
          <Button onClick={resetSearch}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <DataTable<CLeadItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1180 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
    </div>
  );
}

export default LeadPoolPage;
