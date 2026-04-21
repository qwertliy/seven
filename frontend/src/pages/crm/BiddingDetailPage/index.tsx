import { Button, Card, Table, Tag } from "antd";
import { Link, useParams } from "react-router-dom";
import { useMemo } from "react";
import { fetchBiddings, type BiddingListItem } from "@/api/crm";
import { formatCurrency } from "@/components/crm/crmShared";
import "@/styles/common.css";
import { useEffect, useState } from "react";

type ProgressStep = {
  key: string;
  title: string;
  desc: string;
  time: string;
  state: "done" | "current" | "pending";
  icon: string;
};

function buildProgress(status: string): ProgressStep[] {
  const map: Record<string, number> = {
    PENDING: 2,
    SUBMITTED: 3,
    WON: 4,
    LOST: 4,
    ABANDONED: 2,
  };
  const current = map[status] ?? 2;
  const base = [
    { key: "discover", title: "项目发现", desc: "通过招标网站发现项目信息", time: "已完成", icon: "bi-search" },
    { key: "evaluate", title: "项目评估", desc: "评估项目可行性，确定参与投标", time: "已完成", icon: "bi-clipboard-check" },
    { key: "prepare", title: "标书准备", desc: "正在准备投标文件，已完成80%", time: "进行中", icon: "bi-pencil" },
    { key: "submit", title: "提交投标", desc: "待完成标书准备后提交", time: "待进行", icon: "bi-upload" },
    { key: "result", title: "开标评标", desc: "等待开标结果", time: "待进行", icon: "bi-trophy" },
  ];
  return base.map((item, index) => ({
    ...item,
    state: index < current ? "done" : index === current ? "current" : "pending",
  }));
}

function getStatusTag(status?: string) {
  if (status === "WON") return <Tag color="success">已中标</Tag>;
  if (status === "SUBMITTED") return <Tag color="processing">已投标</Tag>;
  if (status === "LOST") return <Tag color="error">未中标</Tag>;
  if (status === "ABANDONED") return <Tag color="default">已放弃</Tag>;
  return <Tag color="warning">准备中</Tag>;
}

function BiddingDetailPage() {
  const { id } = useParams();
  const biddingId = Number(id);
  const [loading, setLoading] = useState(false);
  const [item, setItem] = useState<BiddingListItem | null>(null);

  useEffect(() => {
    const load = async () => {
      setLoading(true);
      try {
        const response = await fetchBiddings({ page: 1, pageSize: 100 });
        setItem(response.items.find((row) => row.id === biddingId) || null);
      } finally {
        setLoading(false);
      }
    };
    void load();
  }, [biddingId]);

  const progress = useMemo(() => buildProgress(item?.status || "PENDING"), [item?.status]);

  const fileColumns = [
    { title: "文件名称", dataIndex: "name" },
    { title: "文件类型", dataIndex: "type" },
    { title: "上传时间", dataIndex: "time" },
    { title: "上传人", dataIndex: "owner" },
    {
      title: "操作",
      key: "actions",
      render: () => (
        <div className="prototype-table-actions">
          <Button size="small" color="default" variant="filled">查看</Button>
          <Button size="small" color="default" variant="filled">下载</Button>
        </div>
      ),
    },
  ];

  const files = [
    { key: 1, name: "投标函.pdf", type: "投标文件", time: "2026-03-28 10:00", owner: item?.ownerName || "-" },
    { key: 2, name: "公司资质证明.pdf", type: "资质文件", time: "2026-03-28 10:05", owner: item?.ownerName || "-" },
    { key: 3, name: "培训方案.pdf", type: "投标文件", time: "2026-03-28 14:00", owner: item?.ownerName || "-" },
    { key: 4, name: "报价明细表.xlsx", type: "报价文件", time: "2026-03-29 09:00", owner: item?.ownerName || "-" },
  ];

  const competitorColumns = [
    { title: "公司名称", dataIndex: "name" },
    { title: "优势分析", dataIndex: "advantage" },
    { title: "劣势分析", dataIndex: "disadvantage" },
    { title: "应对策略", dataIndex: "strategy" },
  ];

  const competitors = [
    { key: 1, name: "重庆XX培训学校", advantage: "本地资源丰富、价格低", disadvantage: "师资力量弱、通过率低", strategy: "强调通过率和服务质量" },
    { key: 2, name: "四川XX教育集团", advantage: "品牌知名度高", disadvantage: "本地服务能力弱", strategy: "强调本地化服务优势" },
  ];

  return (
    <div className="prototype-page-shell">
      <div className="mb-4">
        <Link className="prototype-link inline-flex items-center gap-2" to="/crm/biddings">
          <i className="bi bi-arrow-left" />
          返回招投标列表
        </Link>
      </div>

      <div className="mb-4 rounded-[8px] bg-[linear-gradient(135deg,#1e3a5f_0%,#2d5a87_100%)] p-6 text-white shadow-sm">
        <div className="text-sm text-blue-100">项目编号：{item?.projectCode || `ZB${String(biddingId).padStart(8, "0")}`}</div>
        <div className="mt-2 text-[26px] font-semibold">{item?.biddingName || "招投标详情"}</div>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          {getStatusTag(item?.status)}
          <span className="text-sm text-blue-100">投标截止：{item?.bidDeadline || "-"}</span>
        </div>
        <div className="mt-4 flex flex-wrap gap-8 text-sm text-slate-100">
          <span><i className="bi bi-building mr-1" />{item?.enterpriseName || item?.tenderCompany || "-"}</span>
          <span><i className="bi bi-currency-yen mr-1" />预算金额：{formatCurrency(item?.budgetAmount)}</span>
          <span><i className="bi bi-person mr-1" />负责人：{item?.ownerName || "-"}</span>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,2fr)_360px]">
        <div className="space-y-4">
          <Card title="投标进度" loading={loading}>
            <div className="space-y-4">
              {progress.map((step) => (
                <div key={step.key} className="flex gap-4 border-b border-slate-100 pb-4 last:border-b-0 last:pb-0">
                  <div
                    className={`flex h-10 w-10 items-center justify-center rounded-full text-base ${
                      step.state === "done"
                        ? "bg-emerald-100 text-emerald-600"
                        : step.state === "current"
                          ? "bg-blue-100 text-blue-600"
                          : "bg-slate-100 text-slate-400"
                    }`}
                  >
                    <i className={`bi ${step.icon}`} />
                  </div>
                  <div className="flex-1">
                    <div className="text-sm font-medium text-slate-900">{step.title}</div>
                    <div className="mt-1 text-[13px] text-slate-500">{step.desc}</div>
                    <div className="mt-1 text-xs text-slate-400">{step.time}</div>
                  </div>
                </div>
              ))}
            </div>
          </Card>

          <Card
            title="投标文件"
            extra={
              <Button size="small" type="primary">
                <i className="bi bi-plus mr-1" />
                上传文件
              </Button>
            }
          >
            <Table pagination={false} rowKey="key" columns={fileColumns} dataSource={files} className="prototype-ant-table" />
          </Card>

          <Card title="竞争对手">
            <Table pagination={false} rowKey="key" columns={competitorColumns} dataSource={competitors} className="prototype-ant-table" />
          </Card>

          {item?.status === "LOST" || item?.status === "ABANDONED" ? (
            <Card
              title={
                <span className="text-rose-700">
                  <i className="bi bi-exclamation-triangle mr-2" />
                  流失标复盘分析
                </span>
              }
              className="border border-rose-200"
            >
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <div>
                  <div className="text-xs text-slate-400">中标公司</div>
                  <div className="mt-1 font-semibold">成都XX消防科技有限公司</div>
                </div>
                <div>
                  <div className="text-xs text-slate-400">中标金额</div>
                  <div className="mt-1 font-semibold text-emerald-600">¥420,000</div>
                </div>
                <div className="md:col-span-2">
                  <div className="text-xs text-slate-400">中标公司优势</div>
                  <div className="mt-1 text-sm text-slate-700">价格低15%，持有消防维保一级资质，本地有长期合作关系</div>
                </div>
                <div className="md:col-span-2">
                  <div className="text-xs text-slate-400">我方劣势分析</div>
                  <div className="mt-1 text-sm text-rose-600">报价偏高，缺少维保资质，无该区域服务案例</div>
                </div>
                <div className="md:col-span-2">
                  <div className="text-xs text-slate-400">改进建议</div>
                  <div className="mt-1 text-sm text-blue-600">1. 考虑获取维保资质或合作投标 2. 优化报价策略 3. 提前建立区域案例</div>
                </div>
                <div className="md:col-span-2">
                  <div className="text-xs text-slate-400">是否周期性项目</div>
                  <div className="mt-1 text-sm">
                    <Tag color="warning">是 - 每年3月招标</Tag> → 已同步至招标库
                  </div>
                </div>
              </div>
            </Card>
          ) : null}
        </div>

        <div className="space-y-4">
          <Card title="项目信息" loading={loading}>
            <div className="space-y-4 text-sm">
              <div><div className="text-xs text-slate-400">项目名称</div><div className="mt-1 font-medium">{item?.biddingName || "-"}</div></div>
              <div><div className="text-xs text-slate-400">招标单位</div><div className="mt-1">{item?.enterpriseName || item?.tenderCompany || "-"}</div></div>
              <div><div className="text-xs text-slate-400">项目类型</div><div className="mt-1">{item?.biddingType || "-"}</div></div>
              <div><div className="text-xs text-slate-400">预算金额</div><div className="mt-1 font-semibold text-emerald-600">{formatCurrency(item?.budgetAmount)}</div></div>
              <div><div className="text-xs text-slate-400">投标金额</div><div className="mt-1 font-semibold text-amber-600">{formatCurrency(item?.bidAmount)}</div></div>
              <div><div className="text-xs text-slate-400">投标截止</div><div className="mt-1 font-medium text-rose-600">{item?.bidDeadline || "-"}</div></div>
              <div><div className="text-xs text-slate-400">开标时间</div><div className="mt-1">2026-04-06 09:00</div></div>
            </div>
          </Card>

          <Card title="招标要求">
            <div className="space-y-2 text-[13px] leading-7 text-slate-600">
              <p>1. 投标人须具有独立法人资格</p>
              <p>2. 具有消防培训相关资质</p>
              <p>3. 近3年有类似项目业绩</p>
              <p>4. 投标保证金：¥10,000</p>
              <p>5. 服务期限：合同签订后1年内</p>
            </div>
          </Card>

          <Card title="团队分工">
            <div className="space-y-3">
              {[item?.ownerName || "张伟", "李丽", "王芳"].map((name, index) => (
                <div key={name} className="flex items-center gap-3 border-b border-slate-100 pb-3 last:border-b-0 last:pb-0">
                  <div className={`flex h-9 w-9 items-center justify-center rounded-full text-sm text-white ${index === 0 ? "bg-blue-500" : index === 1 ? "bg-emerald-500" : "bg-amber-500"}`}>
                    {name.slice(0, 1)}
                  </div>
                  <div>
                    <div className="font-medium text-slate-900">{name}</div>
                    <div className="text-xs text-slate-500">{index === 0 ? "项目负责人" : index === 1 ? "标书编写" : "报价审核"}</div>
                  </div>
                </div>
              ))}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}

export default BiddingDetailPage;
