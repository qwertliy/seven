import { useEffect, useMemo, useState } from "react";
import { Alert, Drawer, Form, Input, InputNumber, message, Radio, type TableColumnsType } from "antd";
import DataTable from "@/components/DataTable";
import Select from "@/components/Select";
import {
  createCOrderStudentReplacementApplication,
  fetchCOrderStudentReplacementCandidates,
  type COrderItem,
  type COrderStudentReplacementCandidateResponse,
} from "@/api/crm";
import { STUDENT_GENDER_OPTIONS } from "@/constants/student";
import { formatCurrency } from "@/components/crm/crmShared";

type CandidateOrder = COrderStudentReplacementCandidateResponse["items"][number];

const REGION_OPTIONS = [
  { label: "主城", value: "主城" },
  { label: "区县", value: "区县" },
  { label: "省外", value: "省外" },
];

const EMPLOYMENT_OPTIONS = [
  { label: "在职", value: true },
  { label: "未在职", value: false },
];

type FormValues = {
  targetStudentName: string;
  targetPhone: string;
  targetIdCardNo: string;
  targetGender: string;
  targetAge?: number;
  targetWechat?: string;
  targetEducationLevel?: string;
  targetRegion?: string;
  targetIsEmployed?: boolean;
  targetCompanyName?: string;
  targetCompanyPost?: string;
  targetContactAddress?: string;
  replacementReason: string;
  remark?: string;
};

/**
 * Submit C-order student replacement applications from the deal list.
 */
function StudentReplacementApplicationDrawer({
  order,
  open,
  onClose,
  onSubmitted,
}: {
  order: COrderItem | null;
  open: boolean;
  onClose: () => void;
  onSubmitted?: () => void;
}) {
  const [form] = Form.useForm<FormValues>();
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [candidateData, setCandidateData] = useState<COrderStudentReplacementCandidateResponse | null>(null);
  const [selectedOrderId, setSelectedOrderId] = useState<number>();

  useEffect(() => {
    if (!open || !order?.id) {
      return;
    }
    setLoading(true);
    setCandidateData(null);
    setSelectedOrderId(undefined);
    form.resetFields();
    fetchCOrderStudentReplacementCandidates(order.id)
      .then((data) => {
        setCandidateData(data);
        const defaultOrder = data.items.find((item) => item.id === order.id && item.replaceable) || data.items.find((item) => item.replaceable);
        setSelectedOrderId(defaultOrder?.id);
      })
      .catch((error) => {
        message.error(error instanceof Error ? error.message : "可换人订单查询失败");
      })
      .finally(() => setLoading(false));
  }, [form, open, order?.id]);

  const selectedOrder = useMemo(
    () => candidateData?.items.find((item) => item.id === selectedOrderId),
    [candidateData?.items, selectedOrderId],
  );

  const columns: TableColumnsType<CandidateOrder> = [
    {
      title: "选择",
      key: "select",
      width: 72,
      fixed: "left",
      render: (_, record) => (
        <Radio
          checked={selectedOrderId === record.id}
          disabled={!record.replaceable}
          onChange={() => setSelectedOrderId(record.id)}
        />
      ),
    },
    { title: "订单编号", dataIndex: "orderNo", width: 170 },
    { title: "学员", dataIndex: "customerName", width: 120 },
    { title: "手机号", dataIndex: "phone", width: 130 },
    { title: "产品", dataIndex: "productName", width: 200 },
    { title: "渠道", dataIndex: "channelName", width: 160, render: (value?: string) => value || "-" },
    { title: "金额", dataIndex: "amount", width: 110, render: (value?: number) => formatCurrency(value || 0) },
    {
      title: "可换人",
      dataIndex: "replaceable",
      width: 150,
      render: (value?: boolean, record?: CandidateOrder) => value ? "可换人" : record?.replacementBlockReason || "不可换人",
    },
  ];

  async function handleSubmit() {
    if (!selectedOrder) {
      message.warning("请选择可换人的订单");
      return;
    }
    if (!selectedOrder.replaceable) {
      message.warning(selectedOrder.replacementBlockReason || "当前订单不可换人");
      return;
    }
    const values = await form.validateFields();
    setSubmitting(true);
    try {
      await createCOrderStudentReplacementApplication({
        sourceOrderId: selectedOrder.id,
        ...values,
        targetStudentName: values.targetStudentName.trim(),
        targetPhone: values.targetPhone.trim(),
        targetIdCardNo: values.targetIdCardNo.trim().toUpperCase(),
        targetWechat: values.targetWechat?.trim() || undefined,
        targetEducationLevel: values.targetEducationLevel?.trim() || undefined,
        targetRegion: values.targetRegion,
        targetCompanyName: values.targetCompanyName?.trim() || undefined,
        targetCompanyPost: values.targetCompanyPost?.trim() || undefined,
        targetContactAddress: values.targetContactAddress?.trim() || undefined,
        replacementReason: values.replacementReason.trim(),
        remark: values.remark?.trim() || undefined,
      });
      message.success("换人申请已提交，审批通过后生效");
      onSubmitted?.();
      onClose();
    } catch (error) {
      message.error(error instanceof Error ? error.message : "换人申请提交失败");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Drawer
      open={open}
      width={960}
      title={order ? `换人申请 - ${order.orderNo}` : "换人申请"}
      destroyOnClose
      onClose={onClose}
      extra={(
        <button
          type="button"
          className="ant-btn ant-btn-primary"
          disabled={submitting}
          onClick={handleSubmit}
        >
          发起审核
        </button>
      )}
    >
      <div className="space-y-4">
        <Alert
          type="info"
          showIcon
          message="仅渠道成交且已绑定渠道的订单可发起换人；审批通过后原订单会关闭，并为新学员生成承接订单。"
        />
        <DataTable<CandidateOrder>
          rowKey="id"
          loading={loading}
          columns={columns}
          dataSource={candidateData?.items || []}
          pagination={false}
          scroll={{ x: 1120 }}
        />
        <Form form={form} layout="vertical" initialValues={{ targetGender: "0" }}>
          <div className="grid grid-cols-1 gap-x-4 md:grid-cols-2">
            <Form.Item
              label="新学员姓名"
              name="targetStudentName"
              rules={[{ required: true, message: "请输入新学员姓名" }, { max: 64, message: "最多64个字符" }]}
            >
              <Input placeholder="请输入新学员姓名" />
            </Form.Item>
            <Form.Item
              label="新学员手机号"
              name="targetPhone"
              rules={[
                { required: true, message: "请输入新学员手机号" },
                { pattern: /^1\d{10}$|^[0-9\-+\s]{6,32}$/, message: "请输入正确的手机号" },
              ]}
            >
              <Input placeholder="请输入新学员手机号" />
            </Form.Item>
            <Form.Item
              label="新学员身份证号"
              name="targetIdCardNo"
              rules={[
                { required: true, message: "请输入新学员身份证号" },
                { pattern: /(^\d{15}$)|(^\d{17}[\dXx]$)/, message: "请输入正确的身份证号" },
              ]}
            >
              <Input placeholder="请输入新学员身份证号" />
            </Form.Item>
            <Form.Item label="性别" name="targetGender" rules={[{ required: true, message: "请选择性别" }]}>
              <Select options={STUDENT_GENDER_OPTIONS} searchMode="off" />
            </Form.Item>
            <Form.Item label="年龄" name="targetAge" rules={[{ type: "number", min: 0, max: 120, message: "年龄范围为0-120" }]}>
              <InputNumber className="w-full" placeholder="请输入年龄" />
            </Form.Item>
            <Form.Item label="微信号" name="targetWechat" rules={[{ max: 128, message: "最多128个字符" }]}>
              <Input placeholder="请输入微信号" />
            </Form.Item>
            <Form.Item label="所在地区" name="targetRegion">
              <Select allowClear options={REGION_OPTIONS} placeholder="请选择所在地区" searchMode="off" />
            </Form.Item>
            <Form.Item label="是否在职" name="targetIsEmployed">
              <Select allowClear options={EMPLOYMENT_OPTIONS} placeholder="请选择是否在职" searchMode="off" />
            </Form.Item>
            <Form.Item label="学历" name="targetEducationLevel" rules={[{ max: 64, message: "最多64个字符" }]}>
              <Input placeholder="请输入学历" />
            </Form.Item>
            <Form.Item label="工作单位" name="targetCompanyName" rules={[{ max: 128, message: "最多128个字符" }]}>
              <Input placeholder="请输入工作单位" />
            </Form.Item>
            <Form.Item label="职务" name="targetCompanyPost" rules={[{ max: 128, message: "最多128个字符" }]}>
              <Input placeholder="请输入职务" />
            </Form.Item>
            <Form.Item label="联系地址" name="targetContactAddress" rules={[{ max: 255, message: "最多255个字符" }]}>
              <Input placeholder="请输入联系地址" />
            </Form.Item>
            <Form.Item
              className="md:col-span-2"
              label="换人原因"
              name="replacementReason"
              rules={[{ required: true, message: "请输入换人原因" }, { max: 1000, message: "最多1000个字符" }]}
            >
              <Input.TextArea rows={3} placeholder="请输入换人原因" />
            </Form.Item>
            <Form.Item className="md:col-span-2" label="备注" name="remark" rules={[{ max: 1000, message: "最多1000个字符" }]}>
              <Input.TextArea rows={2} placeholder="请输入备注" />
            </Form.Item>
          </div>
        </Form>
      </div>
    </Drawer>
  );
}

export default StudentReplacementApplicationDrawer;
