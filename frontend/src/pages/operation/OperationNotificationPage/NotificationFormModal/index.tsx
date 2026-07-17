import { useEffect, useMemo, useState } from "react";
import { Button, Form, Input, Modal, Radio, message } from "antd";
import { Send } from "lucide-react";
import { fetchUsers, type UserListItem } from "@/api/auth";
import {
  createOperationNotification,
  sendOperationNotification,
  updateOperationNotification,
  type OperationNotificationItem,
  type OperationNotificationPayload,
} from "@/api/operationNotifications";
import Select from "@/components/Select";
import PermissionControl from "@/components/auth/PermissionControl";
import {
  messageTypeOptions,
  targetTypeOptions,
} from "../constants";

type NotificationFormModalProps = {
  open: boolean;
  record?: OperationNotificationItem | null;
  onClose: () => void;
  onSuccess: () => void;
};

type NotificationFormValues = {
  title: string;
  messageType: string;
  content: string;
  targetType: string;
  targetUserIds?: number[];
  linkUrl?: string;
};

/** Render the create/edit operation notification modal. */
function NotificationFormModal({
  open,
  record,
  onClose,
  onSuccess,
}: NotificationFormModalProps) {
  const [form] = Form.useForm<NotificationFormValues>();
  const [messageApi, contextHolder] = message.useMessage();
  const [users, setUsers] = useState<UserListItem[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const targetType = Form.useWatch("targetType", form);

  useEffect(() => {
    if (!open) return;
    form.setFieldsValue({
      title: record?.title || "",
      messageType: record?.messageType || "SYSTEM",
      content: record?.content || "",
      targetType: record?.targetType || "ALL_USERS",
      targetUserIds: record?.targetUserIds || [],
      linkUrl: record?.linkUrl || "",
    });
    void fetchUsers()
      .then((response) => setUsers(response.items.filter((item) => item.status === "ACTIVE")))
      .catch((error) => {
        messageApi.error(error instanceof Error ? error.message : "加载用户失败");
      });
  }, [form, messageApi, open, record]);

  const userOptions = useMemo(
    () =>
      users.map((user) => ({
        value: user.id,
        label: `${user.realName}（${user.username}）`,
      })),
    [users],
  );

  const submit = async (sendNow: boolean) => {
    try {
      const values = await form.validateFields();
      const payload: OperationNotificationPayload = {
        title: values.title.trim(),
        messageType: values.messageType,
        content: values.content.trim(),
        targetType: values.targetType,
        targetUserIds: values.targetUserIds || [],
        linkUrl: values.linkUrl?.trim() || undefined,
      };
      setSubmitting(true);
      const saved = record
        ? await updateOperationNotification(record.id, payload)
        : await createOperationNotification(payload);
      if (sendNow) {
        await sendOperationNotification(saved.id);
      }
      messageApi.success(sendNow ? "消息发送成功" : "草稿保存成功");
      onSuccess();
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      messageApi.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      title={record ? "编辑消息通知" : "发送通知"}
      open={open}
      width={680}
      destroyOnHidden
      onCancel={onClose}
      footer={
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>取消</Button>
          <Button loading={submitting} onClick={() => void submit(false)}>
            保存草稿
          </Button>
          <PermissionControl permission="operation:notification:send">
            <Button
              type="primary"
              icon={<Send size={15} />}
              loading={submitting}
              onClick={() => void submit(true)}
            >
              立即发送
            </Button>
          </PermissionControl>
        </div>
      }
    >
      {contextHolder}
      <Form form={form} layout="vertical" className="pt-3">
        <Form.Item
          label="消息标题"
          name="title"
          rules={[
            { required: true, message: "请输入消息标题" },
            { max: 255, message: "消息标题不能超过255个字符" },
          ]}
        >
          <Input placeholder="请输入消息标题" showCount maxLength={255} />
        </Form.Item>
        <Form.Item
          label="消息类型"
          name="messageType"
          rules={[{ required: true, message: "请选择消息类型" }]}
        >
          <Select options={messageTypeOptions} searchMode="off" />
        </Form.Item>
        <Form.Item
          label="发送对象"
          name="targetType"
          rules={[{ required: true, message: "请选择发送对象" }]}
        >
          <Radio.Group options={targetTypeOptions} />
        </Form.Item>
        {targetType === "SPECIFIED_USERS" ? (
          <Form.Item
            label="接收用户"
            name="targetUserIds"
            rules={[{ required: true, type: "array", min: 1, message: "请选择接收用户" }]}
          >
            <Select
              mode="multiple"
              options={userOptions}
              placeholder="搜索并选择后台用户"
              maxTagCount="responsive"
            />
          </Form.Item>
        ) : null}
        <Form.Item
          label="消息内容"
          name="content"
          rules={[
            { required: true, message: "请输入消息内容" },
            { max: 5000, message: "消息内容不能超过5000个字符" },
          ]}
        >
          <Input.TextArea rows={6} showCount maxLength={5000} placeholder="请输入消息内容" />
        </Form.Item>
        <Form.Item
          label="跳转链接"
          name="linkUrl"
          rules={[
            { max: 500, message: "跳转链接不能超过500个字符" },
            {
              pattern: /^(\/|https?:\/\/)/,
              message: "请输入站内路径或 http(s) 链接",
            },
          ]}
        >
          <Input placeholder="例如：/education/exam-scores（可选）" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

export default NotificationFormModal;
