import { Avatar, Button, Col, Descriptions, Form, Input, Row, Tag } from "antd";
import type { FormInstance } from "antd";
import type { LoginUser } from "@/api/auth";
import type { FileAsset } from "@/api/storage";
import ImageUploadField from "@/components/ImageUploadField";
import { formatDateTime } from "@/utils/date";

export type ProfileFormValues = {
  email?: string;
  wechat?: string;
  wechatQrCodeFiles: FileAsset[];
};

export type PasswordFormValues = {
  oldPassword: string;
  newPassword: string;
  confirmPassword: string;
};

const statusLabelMap: Record<string, string> = {
  ACTIVE: "启用",
  DISABLED: "禁用",
};

const feishuBindingLabelMap: Record<string, string> = {
  BOUND: "已绑定",
  ACTIVE: "已绑定",
  UNBOUND: "未绑定",
  DISABLED: "已停用",
};

export function fileFromUrl(name: string, url?: string): FileAsset[] {
  if (!url) {
    return [];
  }
  return [{ name, key: url, url }];
}

export function assetUrl(files?: FileAsset[]) {
  return files?.[0]?.url || files?.[0]?.key || undefined;
}

function userInitial(user?: LoginUser | null) {
  return user?.realName?.slice(0, 1) || user?.username?.slice(0, 1) || "用";
}

export function ProfileSummaryCard({
  profile,
  roleText,
}: {
  profile: LoginUser | null;
  roleText: string;
}) {
  return (
    <div className="profile-hero">
      <div className="profile-identity">
        <Avatar size={72} src={profile?.avatar} className="profile-avatar">
          {userInitial(profile)}
        </Avatar>
        <div>
          <div className="profile-name">{profile?.realName || profile?.username || "当前用户"}</div>
          <div className="profile-meta">
            <span>{profile?.username || "-"}</span>
            <span>{roleText}</span>
          </div>
          <div className="profile-tags">
            <Tag color={profile?.status === "ACTIVE" ? "green" : "default"}>
              {statusLabelMap[profile?.status || ""] || "未知状态"}
            </Tag>
            <Tag
              color={
                profile?.feishuBindingStatus &&
                profile.feishuBindingStatus !== "UNBOUND"
                  ? "blue"
                  : "default"
              }
            >
              {feishuBindingLabelMap[profile?.feishuBindingStatus || "UNBOUND"] ||
                profile?.feishuBindingStatus ||
                "未绑定"}
            </Tag>
          </div>
        </div>
      </div>
      <Descriptions column={{ xs: 1, sm: 2, lg: 3 }} size="small" className="profile-summary">
        <Descriptions.Item label="公司">{profile?.companyName || "-"}</Descriptions.Item>
        <Descriptions.Item label="部门">{profile?.departmentName || "-"}</Descriptions.Item>
        <Descriptions.Item label="岗位">{profile?.postName || "-"}</Descriptions.Item>
        <Descriptions.Item label="手机号">{profile?.phone || "-"}</Descriptions.Item>
        <Descriptions.Item label="邮箱">{profile?.email || "-"}</Descriptions.Item>
        <Descriptions.Item label="最近登录">
          {formatDateTime(profile?.lastLoginAt)}
        </Descriptions.Item>
      </Descriptions>
    </div>
  );
}

export function ProfileBaseForm({
  form,
  disabled,
  isSaving,
  onSave,
}: {
  form: FormInstance<ProfileFormValues>;
  disabled: boolean;
  isSaving: boolean;
  onSave: () => void;
}) {
  return (
    <div className="profile-panel">
      <Form form={form} layout="vertical" disabled={disabled}>
        <Row gutter={20}>
          <Col xs={24} md={12}>
            <Form.Item
              name="email"
              label="邮箱"
              rules={[
                { type: "email", message: "请输入正确的邮箱" },
                { max: 128, message: "邮箱不能超过128个字符" },
              ]}
            >
              <Input placeholder="请输入邮箱" />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item
              name="wechat"
              label="微信号"
              rules={[{ max: 100, message: "微信号不能超过100个字符" }]}
            >
              <Input placeholder="请输入微信号" />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="wechatQrCodeFiles" label="微信二维码">
              <ImageUploadField
                bizType="auth/user/wechat-qr"
                imageSize={96}
                label="上传微信二维码"
                visibility="PUBLIC"
              />
            </Form.Item>
          </Col>
        </Row>
        <div className="profile-actions">
          <Button type="primary" loading={isSaving} onClick={onSave}>
            保存资料
          </Button>
        </div>
      </Form>
    </div>
  );
}

export function ProfilePasswordForm({
  form,
  isChanging,
  onChangePassword,
}: {
  form: FormInstance<PasswordFormValues>;
  isChanging: boolean;
  onChangePassword: () => void;
}) {
  return (
    <div className="profile-panel profile-security-panel">
      <Form form={form} layout="vertical">
        <Form.Item
          name="oldPassword"
          label="原密码"
          rules={[{ required: true, message: "原密码不能为空" }]}
        >
          <Input.Password placeholder="请输入原密码" />
        </Form.Item>
        <Form.Item
          name="newPassword"
          label="新密码"
          rules={[
            { required: true, message: "新密码不能为空" },
            { min: 8, message: "新密码至少8位" },
            {
              validator: (_, value: string | undefined) => {
                if (!value || (/[A-Za-z]/.test(value) && /\d/.test(value))) {
                  return Promise.resolve();
                }
                return Promise.reject(new Error("新密码需至少包含字母和数字"));
              },
            },
          ]}
        >
          <Input.Password placeholder="至少8位，包含字母和数字" />
        </Form.Item>
        <Form.Item
          name="confirmPassword"
          label="确认新密码"
          dependencies={["newPassword"]}
          rules={[
            { required: true, message: "请再次输入新密码" },
            ({ getFieldValue }) => ({
              validator(_, value: string | undefined) {
                if (!value || getFieldValue("newPassword") === value) {
                  return Promise.resolve();
                }
                return Promise.reject(new Error("两次输入的新密码不一致"));
              },
            }),
          ]}
        >
          <Input.Password placeholder="请再次输入新密码" />
        </Form.Item>
        <div className="profile-actions">
          <Button type="primary" danger loading={isChanging} onClick={onChangePassword}>
            修改密码
          </Button>
        </div>
      </Form>
    </div>
  );
}
