import { useEffect, useState } from "react";
import { Input, Table, type TableColumnsType, Button, message } from "antd";
import {
  fetchCLeadAssignments,
  type LeadAssignmentRecordItem,
} from "@/api/crm";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";
import { actionTypeLabelMap, dateTimeOrDash, textOrDash } from "../cCrmShared";

function LeadAssignmentPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<LeadAssignmentRecordItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [actionType, setActionType] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchCLeadAssignments({
        keyword: keyword || undefined,
        actionType,
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载分配记录失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const columns: TableColumnsType<LeadAssignmentRecordItem> = [
    { title: "线索", dataIndex: "leadName", fixed: "left", width: 160, render: textOrDash },
    {
      title: "操作类型",
      dataIndex: "actionType",
      width: 120,
      render: (value: string) => actionTypeLabelMap[value] || value || "-",
    },
    { title: "原负责人", dataIndex: "fromOwnerId", width: 120, render: textOrDash },
    { title: "新负责人", dataIndex: "toOwnerId", width: 120, render: textOrDash },
    { title: "操作人", dataIndex: "operatorName", width: 140, render: textOrDash },
    { title: "原因", dataIndex: "reason", width: 220, render: textOrDash },
    { title: "内容", dataIndex: "content", width: 260, render: textOrDash },
    { title: "操作时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
  ];
  const search = () => {
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };
  const resetSearch = () => {
    setKeyword("");
    setActionType(undefined);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="分配管理" />
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input allowClear value={keyword} onChange={(event) => setKeyword(event.target.value)} placeholder="线索姓名 / 电话" />
          </div>
          <div>
            <label className="prototype-filter-label">操作类型</label>
            <Select
              allowClear
              value={actionType}
              onChange={setActionType}
              options={[
                { label: "分配", value: "assign" },
                { label: "领取", value: "claim" },
                { label: "退回公海", value: "release" },
                { label: "历史操作", value: "legacy" },
              ]}
              placeholder="全部类型"
            />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={search}>查询</Button>
          <Button onClick={resetSearch}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <Table<LeadAssignmentRecordItem>
          rowKey="id"
          className="prototype-ant-table crm-table-spacious-pagination"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1320 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>
    </div>
  );
}

export default LeadAssignmentPage;
