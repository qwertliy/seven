import { useEffect, useState } from "react";
import { Button, Input, Table, message, type TableColumnsType } from "antd";
import { fetchCFollowRecords, type FollowRecordItem } from "@/api/crm";
import PageHeader from "@/components/PageHeader";
import Select from "@/components/Select";
import { submitOnEnter } from "@/utils/form";
import "@/styles/common.css";
import { dateTimeOrDash, enumLabel, textOrDash } from "../cCrmShared";

type FollowRecordRow = FollowRecordItem & { bizName?: string };

function FollowRecordListPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [items, setItems] = useState<FollowRecordRow[]>([]);
  const [loading, setLoading] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [bizType, setBizType] = useState<string>();
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [total, setTotal] = useState(0);
  const [queryKey, setQueryKey] = useState(0);

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchCFollowRecords({ keyword: keyword || undefined, bizType, page, pageSize });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载跟进记录失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const columns: TableColumnsType<FollowRecordRow> = [
    { title: "对象", dataIndex: "bizName", width: 160, fixed: "left", render: textOrDash },
    { title: "类型", dataIndex: "bizType", width: 100, render: (value: string) => (value === "lead" ? "线索" : "客户") },
    { title: "跟进方式", dataIndex: "followWay", width: 120, render: (value: string | undefined, record) => enumLabel({}, "FOLLOW_WAY", value || record.recordType) },
    { title: "跟进内容", dataIndex: "content", width: 320, render: textOrDash },
    { title: "下一步动作", dataIndex: "nextAction", width: 220, render: textOrDash },
    { title: "下次跟进", dataIndex: "nextFollowTime", width: 180, render: dateTimeOrDash },
    { title: "跟进人", dataIndex: "creatorName", width: 120, render: textOrDash },
    { title: "创建时间", dataIndex: "createdAt", width: 180, render: dateTimeOrDash },
  ];
  const search = () => {
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };
  const resetSearch = () => {
    setKeyword("");
    setBizType(undefined);
    setPage(1);
    setQueryKey((previous) => previous + 1);
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader title="跟进记录" />
      <div className="prototype-filter-card" onKeyDown={submitOnEnter(search)}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input allowClear value={keyword} onChange={(event) => setKeyword(event.target.value)} placeholder="对象 / 内容" />
          </div>
          <div>
            <label className="prototype-filter-label">对象类型</label>
            <Select allowClear value={bizType} onChange={setBizType} options={[{ label: "线索", value: "lead" }, { label: "客户", value: "customer" }]} placeholder="全部类型" />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button type="primary" onClick={search}>查询</Button>
          <Button onClick={resetSearch}>重置</Button>
        </div>
      </div>
      <div className="prototype-table-card">
        <Table<FollowRecordRow>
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

export default FollowRecordListPage;
