import { useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import { Button, Input, message, type TableColumnsType } from "antd";
import { Link } from "react-router-dom";
import {
  createEnterprise,
  fetchCrmMetaOptions,
  fetchEnterprises,
  updateEnterprise,
  type EnterpriseFormPayload,
  type EnterpriseItem,
  type OptionItem,
} from "@/api/crm";
import PermissionControl from "@/components/auth/PermissionControl";
import MetricCard from "@/components/crm/MetricCard";
import { formatCurrency } from "@/components/crm/crmShared";
import CityCascader from "@/components/CityCascader";
import PageHeader from "@/components/PageHeader";
import UserProfilePopover from "@/components/UserProfilePopover";
import "@/styles/common.css";
import { submitOnEnter } from "@/utils/form";
import { formatRegion, type RegionCodePath } from "@/utils/region";
import EnterpriseFormModal from "./EnterpriseFormModal";
import Select from "@/components/Select";

function EnterpriseListPage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [items, setItems] = useState<EnterpriseItem[]>([]);
  const [users, setUsers] = useState<OptionItem[]>([]);
  const [stats, setStats] = useState({
    total: 0,
    activeCount: 0,
    highValueCount: 0,
    totalContractValue: 0,
  });
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [queryKey, setQueryKey] = useState(0);
  const [total, setTotal] = useState(0);
  const [keyword, setKeyword] = useState("");
  const [status, setStatus] = useState<string>();
  const [city, setCity] = useState<RegionCodePath>();
  const [industry, setIndustry] = useState<string>();
  const [ownerId, setOwnerId] = useState<number>();
  const [editingItem, setEditingItem] = useState<EnterpriseItem | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  const loadData = async () => {
    setLoading(true);
    try {
      const [meta, response] = await Promise.all([
        fetchCrmMetaOptions(),
        fetchEnterprises({
          keyword: keyword || undefined,
          status,
          city: city?.at(-1),
          industry,
          ownerId,
          page,
          pageSize,
        }),
      ]);
      setUsers(meta.users);
      setItems(response.items);
      setStats(response.stats);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(
        error instanceof Error ? error.message : "加载企业数据失败"
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const ownerOptions = useMemo(
    () => users.map((item) => ({ label: item.name, value: item.id })),
    [users]
  );

  const industryOptions = useMemo(() => {
    const values = new Set(items.map((item) => item.industry).filter(Boolean));
    return [...values].map((item) => ({ label: item, value: item }));
  }, [items]);

  const columns: TableColumnsType<EnterpriseItem> = [
    {
      title: "企业名称",
      dataIndex: "enterpriseName",
      width: 220,
      fixed: "left",
      render: (_, record) => (
        <Link className="prototype-link" to={`/crm/enterprises/${record.id}`}>
          {record.enterpriseName}
        </Link>
      ),
    },
    {
      title: "行业",
      dataIndex: "industry",
      width: 120,
      render: (value?: string) => value || "-",
    },
    {
      title: "联系人",
      dataIndex: "contactName",
      width: 120,
      render: (value?: string) => value || "-",
    },
    {
      title: "联系电话",
      dataIndex: "contactPhone",
      width: 140,
      render: (value?: string) => value || "-",
    },
    { title: "城市", dataIndex: "city", width: 180, render: formatRegion },
    {
      title: "客户等级",
      dataIndex: "customerLevel",
      width: 100,
      render: (value?: string) => value || "-",
    },
    { title: "商机数", dataIndex: "opportunityCount", width: 90 },
    { title: "项目数", dataIndex: "projectCount", width: 90 },
    {
      title: "累计金额",
      width: 140,
      render: (_, record) => formatCurrency(record.metrics?.totalContractValue),
    },
    {
      title: "负责人",
      dataIndex: "ownerName",
      width: 150,
      render: (_, record) => (
        <UserProfilePopover userId={record.ownerId} name={record.ownerName} />
      ),
    },
    {
      title: "操作",
      key: "actions",
      width: 180,
      fixed: "right",
      render: (_, record) => (
        <div className="prototype-table-actions">
          <Link to={`/crm/enterprises/${record.id}`}>
            <Button size="small" color="default" variant="filled">
              详情
            </Button>
          </Link>
          <PermissionControl permission="crm:enterprise:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => {
                setEditingItem(record);
                setModalOpen(true);
              }}
            >
              编辑
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  const submitForm = async (payload: EnterpriseFormPayload) => {
    setSubmitting(true);
    try {
      if (editingItem) {
        await updateEnterprise(editingItem.id, payload);
        messageApi.success("企业已更新");
      } else {
        await createEnterprise(payload);
        messageApi.success("企业已创建");
      }
      setModalOpen(false);
      setEditingItem(null);
      setQueryKey((previous) => previous + 1);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "提交失败");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="企业档案"
        actions={
          <PermissionControl permission="crm:enterprise:create">
            <Button
              type="primary"
              icon={<i className="bi bi-plus-lg" />}
              onClick={() => {
                setEditingItem(null);
                setModalOpen(true);
              }}
            >
              新增企业
            </Button>
          </PermissionControl>
        }
      />

      <div className="mb-4 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        <MetricCard value={`${stats.total}`} label="企业总数" />
        <MetricCard
          value={`${stats.activeCount}`}
          label="合作中企业"
          accent="text-emerald-600"
        />
        <MetricCard
          value={`${stats.highValueCount}`}
          label="高价值客户"
          accent="text-blue-600"
        />
        <MetricCard
          value={formatCurrency(stats.totalContractValue)}
          label="累计合作金额"
          accent="text-amber-600"
        />
      </div>

      <div
        className="prototype-filter-card"
        onKeyDown={submitOnEnter(() => {
          setPage(1);
          setQueryKey((previous) => previous + 1);
        })}
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
          <div>
            <label className="prototype-filter-label">关键词</label>
            <Input
              allowClear
              placeholder="企业名称/联系人/电话"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
            />
          </div>
          <div>
            <label className="prototype-filter-label">状态</label>
            <Select
              searchMode="off"
              allowClear
              options={[
                { label: "ACTIVE", value: "ACTIVE" },
                { label: "INACTIVE", value: "INACTIVE" },
              ]}
              placeholder="全部状态"
              value={status}
              onChange={setStatus}
            />
          </div>
          <div>
            <label className="prototype-filter-label">城市</label>
            <CityCascader
              placeholder="全部城市"
              value={city}
              onChange={setCity}
            />
          </div>
          <div>
            <label className="prototype-filter-label">行业</label>
            <Select
              allowClear
              options={industryOptions}
              placeholder="全部行业"
              value={industry}
              onChange={setIndustry}
            />
          </div>
          <div>
            <label className="prototype-filter-label">负责人</label>
            <Select
              allowClear
              options={ownerOptions}
              placeholder="全部负责人"
              value={ownerId}
              onChange={setOwnerId}
            />
          </div>
        </div>
        <div className="mt-4 flex gap-3">
          <Button
            type="primary"
            onClick={() => {
              setPage(1);
              setQueryKey((previous) => previous + 1);
            }}
          >
            查询
          </Button>
          <Button
            onClick={() => {
              setKeyword("");
              setStatus(undefined);
              setCity(undefined);
              setIndustry(undefined);
              setOwnerId(undefined);
              setPage(1);
              setQueryKey((previous) => previous + 1);
            }}
          >
            重置
          </Button>
        </div>
      </div>

      <div className="prototype-table-card">
        <DataTable<EnterpriseItem>
          rowKey="id"
          className="prototype-ant-table"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{ current: page, pageSize, total, showSizeChanger: true }}
          scroll={{ x: 1280 }}
          onChange={(pagination) => {
            setPage(pagination.current || 1);
            setPageSize(pagination.pageSize || 10);
          }}
        />
      </div>

      <EnterpriseFormModal
        open={modalOpen}
        initialValues={editingItem}
        users={users}
        loading={submitting}
        onCancel={() => {
          setModalOpen(false);
          setEditingItem(null);
        }}
        onSubmit={submitForm}
      />
    </div>
  );
}

export default EnterpriseListPage;
