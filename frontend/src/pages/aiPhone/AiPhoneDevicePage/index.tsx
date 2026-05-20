import { useEffect, useMemo, useState } from "react";
import dayjs, { type Dayjs } from "dayjs";
import {
  Button,
  DatePicker,
  Empty,
  Input,
  Modal,
  Progress,
  Space,
  Spin,
  Tabs,
  Tag,
  Timeline,
  message,
  type TableColumnsType,
} from "antd";
import { MapPin, RefreshCcw, Search, ShieldCheck, Smartphone } from "lucide-react";
import {
  executeAiPhoneDeviceAction,
  fetchAiPhoneDeviceApps,
  fetchAiPhoneDeviceDetail,
  fetchAiPhoneDeviceFootprints,
  fetchAiPhoneDeviceOperationLogs,
  fetchAiPhoneDeviceUsageSummary,
  fetchAiPhoneDeviceUsageTimeline,
  fetchAiPhoneDevices,
  type AiPhoneAppUsageSummaryItem,
  type AiPhoneAppUsageTimelineItem,
  type AiPhoneDeviceAppItem,
  type AiPhoneDeviceItem,
  type AiPhoneFootprintItem,
  type AiPhoneOperationLogItem,
} from "@/api/aiPhone";
import DataTable from "@/components/DataTable";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import StatusTag from "@/components/StatusTag";
import { formatDateTime } from "@/utils/date";
import "@/styles/common.css";

const { RangePicker } = DatePicker;

type DateRange = [Dayjs, Dayjs] | null;

const actionLabels: Record<string, string> = {
  WECHAT_SYNC_ALL: "微信数据同步",
  SHUTDOWN: "关机",
  REBOOT: "重启",
  LOCK_SCREEN: "锁屏",
  UNLOCK_SCREEN: "解锁",
};

function displayText(value?: string | number | null) {
  return value === undefined || value === null || value === "" ? "-" : String(value);
}

function formatSpace(value?: number | null) {
  return value === undefined || value === null ? "-" : `${value}G`;
}

function formatStorageText(device: AiPhoneDeviceItem) {
  if (device.actualSpace === undefined || device.actualSpace === null || device.totalSpace === undefined || device.totalSpace === null) {
    return "-";
  }
  return `已使用${formatSpace(device.actualSpace)}/${formatSpace(device.totalSpace)}`;
}

function formatDateParam(value?: Dayjs) {
  return value ? value.format("YYYY-MM-DD") : undefined;
}

function renderDeviceStatus(record: AiPhoneDeviceItem) {
  if (record.statusText === "在线") {
    return <StatusTag variant="success" label="在线" />;
  }
  if (record.statusText === "离线") {
    return <StatusTag variant="danger" label="离线" />;
  }
  return <StatusTag variant="warning" label={record.statusText || "未知"} />;
}

function batteryColor(value?: number | null) {
  if (value === undefined || value === null) return "#999";
  if (value <= 15) return "#ff4d4f";
  if (value <= 40) return "#fa8c16";
  return "#52c41a";
}

function appIcon(src?: string, name?: string) {
  if (!src) {
    return (
      <div className="d-inline-flex align-items-center justify-content-center rounded bg-light border" style={{ width: 32, height: 32 }}>
        <Smartphone size={16} />
      </div>
    );
  }
  return <img src={src} alt={name || "应用"} className="rounded" style={{ width: 32, height: 32, objectFit: "cover" }} />;
}

function timelineAppIcon(src?: string, name?: string) {
  if (!src) {
    return (
      <div className="d-inline-flex align-items-center justify-content-center rounded bg-light border" style={{ width: 18, height: 18 }}>
        <Smartphone size={12} />
      </div>
    );
  }
  return <img src={src} alt={name || "应用"} className="rounded" style={{ width: 18, height: 18, objectFit: "cover" }} />;
}

function DeviceOverview({ device }: { device: AiPhoneDeviceItem }) {
  const detailItems = [
    { label: "设备SN", value: displayText(device.deviceSn) },
    { label: "所在区域", value: displayText(device.areaName) },
    { label: "激活时间", value: formatDateTime(device.activeAt) },
    { label: "DPC版本", value: displayText(device.dpcVersion) },
    { label: "更新时间", value: formatDateTime(device.updatedAt) },
    { label: "型号", value: displayText(device.model) },
    {
      label: "电量",
      value: <span style={{ color: batteryColor(device.battery) }}>{displayText(device.battery)}%</span>,
    },
    { label: "ROM", value: displayText(device.romVersion) },
    { label: "设备状态", value: renderDeviceStatus(device) },
    { label: "品牌", value: displayText(device.brand) },
    {
      label: "存储空间",
      value: (
        <div style={{ width: 160 }}>
          <Progress percent={device.storagePercent ?? 0} size="small" strokeColor="#52c41a" />
          <div className="text-muted small">{formatStorageText(device)}</div>
        </div>
      ),
    },
    { label: "系统版本", value: displayText(device.systemVersion) },
  ];

  return (
    <div className="mb-3" style={{ display: "flex", alignItems: "flex-start", gap: 18, width: "100%" }}>
      <div className="border rounded p-3 d-flex align-items-center justify-content-center" style={{ width: 90, height: 150, flex: "0 0 90px" }}>
        <div className="border border-4 rounded d-flex align-items-center justify-content-center" style={{ width: 64, height: 118, color: "#8bc34a", borderColor: "#999" }}>
          <Smartphone size={44} />
        </div>
      </div>
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(3, minmax(180px, 1fr))",
          columnGap: 36,
          rowGap: 12,
          flex: "1 1 auto",
          minWidth: 0,
          paddingTop: 4,
        }}
      >
        {detailItems.map((item) => (
          <div key={item.label} style={{ display: "flex", alignItems: "center", minWidth: 0 }}>
            <span style={{ flex: "0 0 auto", color: "#4b5563", opacity: 1 }}>{item.label}：</span>
            <span style={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", color: "#111827", opacity: 1 }}>{item.value}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function DeviceDetailModal({
  device,
  onClose,
  messageApi,
}: {
  device: AiPhoneDeviceItem;
  onClose: () => void;
  messageApi: ReturnType<typeof message.useMessage>[0];
}) {
  const [activeTab, setActiveTab] = useState("apps");
  const [apps, setApps] = useState<AiPhoneDeviceAppItem[]>([]);
  const [appsLoading, setAppsLoading] = useState(false);
  const [appKeyword, setAppKeyword] = useState("");
  const [usageSummary, setUsageSummary] = useState<AiPhoneAppUsageSummaryItem[]>([]);
  const [usageSummaryTotal, setUsageSummaryTotal] = useState("0时0分0秒");
  const [usageLoading, setUsageLoading] = useState(false);
  const [usageRange, setUsageRange] = useState<DateRange>([dayjs(), dayjs()]);
  const [timeline, setTimeline] = useState<AiPhoneAppUsageTimelineItem[]>([]);
  const [timelineTotal, setTimelineTotal] = useState("0时0分0秒");
  const [timelineLoading, setTimelineLoading] = useState(false);
  const [timelineDate, setTimelineDate] = useState<Dayjs | null>(dayjs());
  const [logs, setLogs] = useState<AiPhoneOperationLogItem[]>([]);
  const [logsLoading, setLogsLoading] = useState(false);
  const [logKeyword, setLogKeyword] = useState("");
  const [logRange, setLogRange] = useState<DateRange>([dayjs().subtract(7, "day"), dayjs()]);
  const [logPage, setLogPage] = useState(1);
  const [logPageSize, setLogPageSize] = useState(10);
  const [logTotal, setLogTotal] = useState(0);
  const [footprints, setFootprints] = useState<AiPhoneFootprintItem[]>([]);
  const [footprintsLoading, setFootprintsLoading] = useState(false);
  const [footprintRange, setFootprintRange] = useState<DateRange>(null);

  const deviceSn = device.deviceSn || "";
  const deviceId = device.deviceId;

  const loadApps = async () => {
    if (!deviceSn) return;
    setAppsLoading(true);
    try {
      const response = await fetchAiPhoneDeviceApps(deviceSn, {
        deviceId,
        keyword: appKeyword.trim() || undefined,
      });
      setApps(response.items);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载已安装应用失败");
      setApps([]);
    } finally {
      setAppsLoading(false);
    }
  };

  const loadUsageSummary = async () => {
    if (!deviceSn) return;
    setUsageLoading(true);
    try {
      const response = await fetchAiPhoneDeviceUsageSummary(deviceSn, {
        deviceId,
        beginDate: formatDateParam(usageRange?.[0]),
        endDate: formatDateParam(usageRange?.[1]),
      });
      setUsageSummary(response.items);
      setUsageSummaryTotal(response.totalUseTime || "0时0分0秒");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载应用使用统计失败");
      setUsageSummary([]);
      setUsageSummaryTotal("0时0分0秒");
    } finally {
      setUsageLoading(false);
    }
  };

  const loadTimeline = async () => {
    if (!deviceSn) return;
    setTimelineLoading(true);
    try {
      const response = await fetchAiPhoneDeviceUsageTimeline(deviceSn, {
        deviceId,
        today: formatDateParam(timelineDate ?? undefined),
      });
      setTimeline(response.items);
      setTimelineTotal(response.totalUseTime || "0时0分0秒");
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载使用时间轴失败");
      setTimeline([]);
      setTimelineTotal("0时0分0秒");
    } finally {
      setTimelineLoading(false);
    }
  };

  const loadLogs = async () => {
    if (!deviceSn) return;
    setLogsLoading(true);
    try {
      const response = await fetchAiPhoneDeviceOperationLogs(deviceSn, {
        deviceId,
        page: logPage,
        pageSize: logPageSize,
        beginDate: formatDateParam(logRange?.[0]),
        endDate: formatDateParam(logRange?.[1]),
        keyword: logKeyword.trim() || undefined,
      });
      setLogs(response.items);
      setLogTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载设备操作日志失败");
      setLogs([]);
      setLogTotal(0);
    } finally {
      setLogsLoading(false);
    }
  };

  const loadFootprints = async () => {
    if (!deviceSn) return;
    setFootprintsLoading(true);
    try {
      const response = await fetchAiPhoneDeviceFootprints(deviceSn, {
        beginDate: formatDateParam(footprintRange?.[0]),
        endDate: formatDateParam(footprintRange?.[1]),
      });
      setFootprints(response.items);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载足迹失败");
      setFootprints([]);
    } finally {
      setFootprintsLoading(false);
    }
  };

  useEffect(() => {
    void loadApps();
  }, [deviceSn]);

  useEffect(() => {
    if (activeTab === "usage") void loadUsageSummary();
    if (activeTab === "timeline") void loadTimeline();
    if (activeTab === "logs") void loadLogs();
    if (activeTab === "footprints") void loadFootprints();
  }, [activeTab]);

  useEffect(() => {
    if (activeTab === "logs") void loadLogs();
  }, [logPage, logPageSize]);

  const appColumns: TableColumnsType<AiPhoneDeviceAppItem> = [
    {
      title: "应用名称",
      dataIndex: "appName",
      width: 210,
      render: (value: string | undefined, record) => (
        <Space>
          {appIcon(record.appIcon, value)}
          <div>
            <div>{displayText(value)}</div>
            <div className="text-muted small">{displayText(record.packageName)}</div>
          </div>
        </Space>
      ),
    },
    { title: "版本", dataIndex: "versionText", width: 150, render: displayText },
    { title: "使用策略", dataIndex: "statusText", width: 120, render: (value) => <Tag color="blue">{displayText(value)}</Tag> },
    { title: "应用类型", dataIndex: "typeText", width: 120, render: displayText },
    { title: "管控状态", dataIndex: "controlStatusText", width: 120, render: displayText },
    { title: "运行状态", dataIndex: "isRunning", width: 110, render: (value: boolean | undefined) => (value ? <Tag color="green">运行中</Tag> : <Tag>未运行</Tag>) },
    { title: "安装时间", dataIndex: "firstInstallTime", width: 170, render: (value?: string) => formatDateTime(value) },
    { title: "更新时间", dataIndex: "lastUpdateTime", width: 170, render: (value?: string) => formatDateTime(value) },
  ];

  const usageColumns: TableColumnsType<AiPhoneAppUsageSummaryItem> = [
    {
      title: "应用",
      dataIndex: "appName",
      width: 220,
      render: (value: string | undefined, record) => (
        <Space>
          {appIcon(record.appIcon, value)}
          <div>
            <div>{displayText(value)}</div>
            <div className="text-muted small">{displayText(record.packageName)}</div>
          </div>
        </Space>
      ),
    },
    { title: "使用时长", dataIndex: "useTime", width: 140, render: displayText },
    { title: "启动次数", dataIndex: "launchCount", width: 110, render: displayText },
  ];

  const tabs = [
    {
      key: "apps",
      label: "已安装应用",
      children: (
        <div>
          <Space className="mb-3" wrap>
            <Input
              allowClear
              placeholder="搜索应用名称或包名"
              value={appKeyword}
              onChange={(event) => setAppKeyword(event.target.value)}
              onPressEnter={() => void loadApps()}
              style={{ width: 260 }}
            />
            <Button icon={<Search size={16} />} onClick={() => void loadApps()}>查询</Button>
          </Space>
          <DataTable<AiPhoneDeviceAppItem>
            rowKey={(record) => String(record.deviceAppId ?? record.packageName ?? record.appName)}
            columns={appColumns}
            dataSource={apps}
            loading={appsLoading}
            pagination={false}
          />
        </div>
      ),
    },
    {
      key: "usage",
      label: "应用使用统计",
      children: (
        <div>
          <Space className="mb-3" wrap>
            <RangePicker value={usageRange} onChange={(value) => setUsageRange(value)} />
            <Button icon={<Search size={16} />} onClick={() => void loadUsageSummary()}>查询</Button>
            <Tag color="green">总使用时长：{usageSummaryTotal}</Tag>
          </Space>
          <DataTable<AiPhoneAppUsageSummaryItem>
            rowKey={(record) => String(record.deviceAppId ?? record.packageName ?? record.appName)}
            columns={usageColumns}
            dataSource={usageSummary}
            loading={usageLoading}
            pagination={false}
          />
        </div>
      ),
    },
    {
      key: "timeline",
      label: "使用时间轴",
      children: (
        <div>
          <Space className="mb-3" wrap>
            <DatePicker value={timelineDate} onChange={setTimelineDate} />
            <Button icon={<RefreshCcw size={16} />} onClick={() => void loadTimeline()}>刷新</Button>
            <Tag color="green">当日总时长：{timelineTotal}</Tag>
          </Space>
          <Spin spinning={timelineLoading}>
            {timeline.length ? (
              <Timeline
                items={timeline.map((item) => ({
                  color: "blue",
                  children: (
                    <div>
                      <div className="d-flex align-items-center gap-2 mb-2">
                        <span className="fw-semibold">{displayText(item.time)}</span>
                        <span className="text-muted small">|</span>
                        <span className="text-primary small">使用了{displayText(item.useTime)}</span>
                        <span className="text-muted small">|</span>
                      </div>
                      <Space wrap size={[8, 8]}>
                        {item.apps.map((app) => (
                          <div
                            key={`${item.time}-${app.appName}`}
                            className="d-inline-flex align-items-center gap-2 border rounded px-2 py-1 bg-light"
                            style={{ minWidth: 150, minHeight: 34 }}
                          >
                            {timelineAppIcon(app.appIcon, app.appName)}
                            <span className="small">{displayText(app.appName)}</span>
                            <span className="small text-success">{displayText(app.useTime)}</span>
                          </div>
                        ))}
                      </Space>
                    </div>
                  ),
                }))}
              />
            ) : (
              <Empty description="暂无使用时间轴数据" />
            )}
          </Spin>
        </div>
      ),
    },
    {
      key: "logs",
      label: "设备操作日志",
      children: (
        <div>
          <Space className="mb-3" wrap>
            <RangePicker value={logRange} onChange={(value) => setLogRange(value)} />
            <Input
              allowClear
              placeholder="搜索操作内容"
              value={logKeyword}
              onChange={(event) => setLogKeyword(event.target.value)}
              onPressEnter={() => {
                setLogPage(1);
                void loadLogs();
              }}
              style={{ width: 220 }}
            />
            <Button
              icon={<Search size={16} />}
              onClick={() => {
                setLogPage(1);
                void loadLogs();
              }}
            >
              查询
            </Button>
          </Space>
          <DataTable<AiPhoneOperationLogItem>
            rowKey={(record) => String(record.logId ?? `${record.logDate}-${record.operation}`)}
            columns={[
              {
                title: "操作时间",
                dataIndex: "logDate",
                width: 170,
                render: (value: string | undefined, record: AiPhoneOperationLogItem) =>
                  formatDateTime(value || record.createdAt),
              },
              { title: "操作内容", dataIndex: "operation", width: 220, render: displayText },
              { title: "操作人", dataIndex: "createUser", width: 140, render: displayText },
              { title: "IP地址", dataIndex: "ip", width: 140, render: displayText },
              { title: "备注", dataIndex: "content", width: 260, render: displayText },
            ]}
            dataSource={logs}
            loading={logsLoading}
            pagination={{
              current: logPage,
              pageSize: logPageSize,
              total: logTotal,
              showTotal: (value) => `共 ${value} 条日志`,
              onChange: (nextPage, nextPageSize) => {
                setLogPage(nextPage);
                setLogPageSize(nextPageSize);
              },
            }}
          />
        </div>
      ),
    },
    {
      key: "footprints",
      label: "TA的足迹",
      children: (
        <div>
          <Space className="mb-3" wrap>
            <RangePicker value={footprintRange} onChange={(value) => setFootprintRange(value)} />
            <Button icon={<Search size={16} />} onClick={() => void loadFootprints()}>查询</Button>
          </Space>
          <Spin spinning={footprintsLoading}>
            {footprints.length ? (
              <Timeline
                items={footprints.map((item) => ({
                  dot: <MapPin size={14} />,
                  children: (
                    <div>
                      <div className="fw-semibold">{formatDateTime(item.date)}</div>
                      <div>{displayText(item.detailAddress || item.address || item.location)}</div>
                      <div className="text-muted small">{displayText(item.location)}</div>
                    </div>
                  ),
                }))}
              />
            ) : (
              <Empty description="暂无足迹数据" />
            )}
          </Spin>
        </div>
      ),
    },
  ];

  return (
    <Modal
      open
      title={`设备详情 - ${displayText(device.deviceSn)}`}
      onCancel={onClose}
      width="min(1180px, 96vw)"
      footer={<Button onClick={onClose}>关闭</Button>}
    >
      <DeviceOverview device={device} />
      <Tabs activeKey={activeTab} onChange={setActiveTab} items={tabs} />
    </Modal>
  );
}

function AiPhoneDevicePage() {
  const [messageApi, contextHolder] = message.useMessage();
  const [modalApi, modalContextHolder] = Modal.useModal();
  const [items, setItems] = useState<AiPhoneDeviceItem[]>([]);
  const [keyword, setKeyword] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [queryKey, setQueryKey] = useState(0);
  const [detail, setDetail] = useState<AiPhoneDeviceItem | null>(null);

  const loadData = async () => {
    setLoading(true);
    try {
      const response = await fetchAiPhoneDevices({
        keyword: keyword.trim() || undefined,
        page,
        pageSize,
      });
      setItems(response.items);
      setTotal(response.total);
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载手机管控列表失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [page, pageSize, queryKey]);

  const openDetail = async (record: AiPhoneDeviceItem) => {
    if (!record.deviceSn) return;
    setLoading(true);
    try {
      setDetail(await fetchAiPhoneDeviceDetail(record.deviceSn));
    } catch (error) {
      messageApi.error(error instanceof Error ? error.message : "加载设备详情失败");
    } finally {
      setLoading(false);
    }
  };

  const confirmAction = (record: AiPhoneDeviceItem, action: string) => {
    if (!record.deviceSn) {
      messageApi.error("设备编号为空，无法执行操作");
      return;
    }
    modalApi.confirm({
      title: `${actionLabels[action]}确认`,
      content: `确定要对设备 ${record.deviceSn} 执行${actionLabels[action]}操作吗？`,
      okText: "确认执行",
      cancelText: "取消",
      onOk: async () => {
        await executeAiPhoneDeviceAction(record.deviceSn!, {
          action,
          deviceId: record.deviceId,
          employeeNo: record.employeeId,
        });
        messageApi.success(`${actionLabels[action]}指令已提交`);
        await loadData();
      },
    });
  };

  const columns: TableColumnsType<AiPhoneDeviceItem> = useMemo(
    () => [
      {
        title: "设备唯一编号",
        dataIndex: "deviceSn",
        width: 190,
        render: (value: string | undefined) => displayText(value),
      },
      {
        title: "当前使用员工",
        dataIndex: "employeeName",
        width: 150,
        render: (_value: string | undefined, record) => (
          <div>
            <div>{displayText(record.employeeName)}</div>
            <div className="text-muted small">{displayText(record.departmentName)}</div>
          </div>
        ),
      },
      {
        title: "状态",
        dataIndex: "statusText",
        width: 110,
        render: (_value: string | undefined, record) => renderDeviceStatus(record),
      },
      {
        title: "品牌-型号",
        key: "brandModel",
        width: 180,
        render: (_value, record) =>
          displayText([record.brand, record.model].filter(Boolean).join(" - ")),
      },
      {
        title: "电量",
        dataIndex: "battery",
        width: 90,
        render: (value: number | null | undefined) => (
          <span style={{ color: batteryColor(value) }}>
            {value === undefined || value === null ? "-" : `${value}%`}
          </span>
        ),
      },
      {
        title: "存储空间",
        key: "storage",
        width: 230,
        render: (_value, record) => (
          <div style={{ minWidth: 190 }}>
            <Progress
              percent={record.storagePercent ?? 0}
              size="small"
              showInfo
              strokeColor="#52c41a"
            />
            <div className="text-muted small">
              {formatSpace(record.actualSpace)} / {formatSpace(record.totalSpace)}
            </div>
          </div>
        ),
      },
      {
        title: "当前SIM卡手机号",
        dataIndex: "currentSimMobile",
        width: 150,
        render: (value: string | undefined) => displayText(value),
      },
      {
        title: "DPC版本",
        dataIndex: "dpcVersion",
        width: 110,
        render: (value: string | undefined) =>
          value ? <span className="prototype-status-tag info">{value}</span> : "-",
      },
      {
        title: "操作",
        key: "actions",
        width: 420,
        render: (_value, record) => (
          <Space className="prototype-table-actions" size={4} wrap>
            <Button size="small" color="default" variant="filled" onClick={() => void openDetail(record)}>
              详情
            </Button>
            <PermissionControl permission="ai-phone:device:control">
              <Button size="small" color="default" variant="filled" onClick={() => confirmAction(record, "WECHAT_SYNC_ALL")}>
                微信数据同步
              </Button>
              <Button size="small" color="danger" variant="filled" onClick={() => confirmAction(record, "SHUTDOWN")}>
                关机
              </Button>
              <Button size="small" color="default" variant="filled" onClick={() => confirmAction(record, "REBOOT")}>
                重启
              </Button>
              <Button
                size="small"
                color="default"
                variant="filled"
                onClick={() => confirmAction(record, record.isLocked ? "UNLOCK_SCREEN" : "LOCK_SCREEN")}
              >
                {record.isLocked ? "解锁" : "锁屏"}
              </Button>
            </PermissionControl>
          </Space>
        ),
      },
    ],
    []
  );

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      {modalContextHolder}
      <PageHeader
        title="手机管控"
        actions={
          <Space wrap>
            <Input.Search
              allowClear
              placeholder="搜索设备编号、员工姓名"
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

      <div className="prototype-form-alert mb-3">
        <ShieldCheck size={16} className="me-1" />
        点击“微信数据同步”后，1小时内会将该设备微信数据提交至后台。同步前请确保员工手机处于联网状态。
      </div>

      <DataTable<AiPhoneDeviceItem>
        rowKey={(record) => String(record.deviceSn ?? record.deviceId ?? "")}
        columns={columns}
        dataSource={items}
        loading={loading}
        pagination={{
          current: page,
          pageSize,
          total,
          showSizeChanger: true,
          showTotal: (value) => `共 ${value} 台设备`,
          onChange: (nextPage, nextPageSize) => {
            setPage(nextPage);
            setPageSize(nextPageSize);
          },
        }}
      />
      {detail ? <DeviceDetailModal device={detail} messageApi={messageApi} onClose={() => setDetail(null)} /> : null}
    </div>
  );
}

export default AiPhoneDevicePage;
