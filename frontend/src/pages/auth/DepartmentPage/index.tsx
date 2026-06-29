import { type Key, useEffect, useMemo, useState } from "react";
import DataTable from "@/components/DataTable";
import {
  Button,
  Col,
  Form,
  Input,
  InputNumber,
  List,
  Modal,
  Row,
  Space,
  message,
  type TableColumnsType,
} from "antd";
import { useNavigate } from "react-router-dom";
import {
  createCompany,
  createDepartment,
  createOrganizationSite,
  deleteCompany,
  deleteDepartment,
  deleteOrganizationSite,
  fetchCompanies,
  fetchDepartments,
  fetchOrganizationSites,
  fetchUsers,
  updateCompany,
  updateDepartment,
  updateOrganizationSite,
  type CompanyFormPayload,
  type CompanyItem,
  type DepartmentItem,
  type OrganizationSiteItem,
  type OrganizationSitePayload,
  type UserListItem,
} from "@/api/auth";
import PermissionControl from "@/components/auth/PermissionControl";
import PageHeader from "@/components/PageHeader";
import StatusTag from "@/components/StatusTag";
import UserProfilePopover from "@/components/UserProfilePopover";
import "@/styles/common.css";
import "./index.css";
import Select from "@/components/Select";

type DeptNode = DepartmentItem & { children: DeptNode[] };

type CompanyModalState =
  | { type: "none" }
  | { type: "create" }
  | { type: "edit"; company: CompanyItem }
  | { type: "delete"; company: CompanyItem };

type SiteModalState =
  | { type: "none" }
  | { type: "create"; companyId: number }
  | { type: "edit"; site: OrganizationSiteItem }
  | { type: "delete"; site: OrganizationSiteItem };

type DepartmentModalState =
  | { type: "none" }
  | { type: "create"; companyId: number; siteId: number; parentId?: number }
  | { type: "edit"; dept: DepartmentItem }
  | { type: "delete"; dept: DepartmentItem };

function buildTree(flat: DepartmentItem[]): DeptNode[] {
  const map = new Map<number, DeptNode>();
  flat.forEach((d) => map.set(d.id, { ...d, children: [] }));
  const roots: DeptNode[] = [];
  flat.forEach((d) => {
    if (d.parentId != null && map.has(d.parentId)) {
      map.get(d.parentId)!.children.push(map.get(d.id)!);
    } else {
      roots.push(map.get(d.id)!);
    }
  });
  return roots;
}

function getCompanyDisplayName(company?: CompanyItem): string {
  return company?.shortName || company?.name || "未选择公司";
}

function CompanyFormModal({
  mode,
  company,
  onClose,
  onSaved,
}: {
  mode: "create" | "edit";
  company?: CompanyItem;
  onClose: () => void;
  onSaved: (saved: CompanyItem) => void;
}) {
  const [form] = Form.useForm();
  const [isSaving, setIsSaving] = useState(false);

  async function handleSubmit() {
    const values = await form.validateFields();
    setIsSaving(true);
    try {
      const payload: CompanyFormPayload = {
        name: values.name.trim(),
        shortName: values.shortName.trim(),
        creditCode: values.creditCode?.trim() || undefined,
        legalPerson: values.legalPerson?.trim() || undefined,
        contactPhone: values.contactPhone?.trim() || undefined,
        address: values.address?.trim() || undefined,
        logoUrl: values.logoUrl?.trim() || undefined,
        status: values.status,
        remark: values.remark?.trim() || undefined,
      };
      const saved =
        mode === "create"
          ? await createCompany(payload)
          : await updateCompany(company!.id, payload);
      onSaved(saved);
    } catch (err) {
      if (err && typeof err === "object" && "errorFields" in err) return;
      form.setFields([
        {
          name: "shortName",
          errors: [err instanceof Error ? err.message : "保存失败"],
        },
      ]);
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <Modal
      open
      title={mode === "create" ? "新增公司" : "编辑公司"}
      onCancel={onClose}
      width={620}
      footer={
        <div className="d-flex gap-2 justify-content-end">
          <Button onClick={onClose}>取消</Button>
          <PermissionControl permission={mode === "create" ? "auth:department:create" : "auth:department:update"}>
            <Button type="primary" loading={isSaving} onClick={handleSubmit}>
              确认保存
            </Button>
          </PermissionControl>
        </div>
      }
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{
          name: company?.name ?? "",
          shortName: company?.shortName ?? "",
          creditCode: company?.creditCode ?? "",
          legalPerson: company?.legalPerson ?? "",
          contactPhone: company?.contactPhone ?? "",
          address: company?.address ?? "",
          logoUrl: company?.logoUrl ?? "",
          status: company?.status ?? "ACTIVE",
          remark: company?.remark ?? "",
        }}
      >
        <Row gutter={16}>
          <Col xs={24} md={12}>
            <Form.Item
              name="shortName"
              label="公司简称"
              rules={[
                { required: true, message: "公司简称不能为空" },
                { max: 64, message: "公司简称不能超过64个字符" },
              ]}
            >
              <Input placeholder="请输入公司简称" />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item
              name="name"
              label="公司全称"
              rules={[
                { required: true, message: "公司全称不能为空" },
                { max: 128, message: "公司全称不能超过128个字符" },
              ]}
            >
              <Input placeholder="请输入公司全称" />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="creditCode" label="统一社会信用代码">
              <Input placeholder="请输入统一社会信用代码" />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="legalPerson" label="法人代表">
              <Input placeholder="请输入法人代表" />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="contactPhone" label="联系电话">
              <Input placeholder="请输入联系电话" />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="status" label="状态">
              <Select
                searchMode="off"
                options={[
                  { value: "ACTIVE", label: "启用" },
                  { value: "DISABLED", label: "禁用" },
                ]}
              />
            </Form.Item>
          </Col>
        </Row>
        <Form.Item name="address" label="公司地址">
          <Input placeholder="请输入公司地址" />
        </Form.Item>
        <Form.Item name="logoUrl" label="Logo 地址">
          <Input placeholder="请输入 Logo URL" />
        </Form.Item>
        <Form.Item name="remark" label="备注">
          <Input.TextArea rows={2} placeholder="备注（选填）" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

function SiteFormModal({
  mode,
  companyId,
  site,
  onClose,
  onSaved,
}: {
  mode: "create" | "edit";
  companyId: number;
  site?: OrganizationSiteItem;
  onClose: () => void;
  onSaved: (saved: OrganizationSiteItem) => void;
}) {
  const [form] = Form.useForm();
  const [isSaving, setIsSaving] = useState(false);

  async function handleSubmit() {
    const values = await form.validateFields();
    setIsSaving(true);
    try {
      const payload: OrganizationSitePayload = {
        companyId,
        siteCode: values.siteCode?.trim() || undefined,
        siteName: values.siteName.trim(),
        siteType: "BRANCH",
        contactPerson: values.contactPerson?.trim() || undefined,
        contactPhone: values.contactPhone?.trim() || undefined,
        address: values.address?.trim() || undefined,
        capacity: values.capacity,
        sort: values.sort ?? 0,
        status: values.status,
        isDefault: Boolean(values.isDefault),
        remark: values.remark?.trim() || undefined,
      };
      const saved =
        mode === "create"
          ? await createOrganizationSite(payload)
          : await updateOrganizationSite(site!.id, payload);
      onSaved(saved);
    } catch (err) {
      if (err && typeof err === "object" && "errorFields" in err) return;
      form.setFields([{ name: "siteName", errors: [err instanceof Error ? err.message : "保存失败"] }]);
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <Modal
      open
      title={mode === "create" ? "新增站点" : "编辑站点"}
      onCancel={onClose}
      width={620}
      footer={
        <div className="d-flex gap-2 justify-content-end">
          <Button onClick={onClose}>取消</Button>
          <PermissionControl anyOf={mode === "create" ? ["auth:site:create", "settings:site:create"] : ["auth:site:update", "settings:site:update"]}>
            <Button type="primary" loading={isSaving} onClick={handleSubmit}>
              确认保存
            </Button>
          </PermissionControl>
        </div>
      }
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{
          siteCode: site?.siteCode ?? "",
          siteName: site?.siteName ?? "",
          contactPerson: site?.contactPerson ?? "",
          contactPhone: site?.contactPhone ?? "",
          address: site?.address ?? "",
          capacity: site?.capacity,
          sort: site?.sort ?? 0,
          status: site?.status ?? "ACTIVE",
          isDefault: site?.isDefault ?? false,
          remark: site?.remark ?? "",
        }}
      >
        <Row gutter={16}>
          <Col xs={24} md={12}>
            <Form.Item name="siteName" label="站点名称" rules={[{ required: true, message: "站点名称不能为空" }]}>
              <Input placeholder="请输入站点名称" />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="siteCode" label="站点编码">
              <Input placeholder="留空由系统生成" />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="contactPerson" label="联系人">
              <Input placeholder="请输入联系人" />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="contactPhone" label="联系电话">
              <Input placeholder="请输入联系电话" />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="capacity" label="容量">
              <InputNumber style={{ width: "100%" }} min={0} />
            </Form.Item>
          </Col>
          <Col xs={24} md={6}>
            <Form.Item name="sort" label="排序">
              <InputNumber style={{ width: "100%" }} min={0} />
            </Form.Item>
          </Col>
          <Col xs={24} md={6}>
            <Form.Item name="status" label="状态">
              <Select
                searchMode="off"
                options={[
                  { value: "ACTIVE", label: "启用" },
                  { value: "DISABLED", label: "禁用" },
                ]}
              />
            </Form.Item>
          </Col>
        </Row>
        <Form.Item name="address" label="站点地址">
          <Input placeholder="请输入站点地址" />
        </Form.Item>
        <Form.Item name="isDefault" label="默认站点">
          <Select
            searchMode="off"
            options={[
              { value: true, label: "是" },
              { value: false, label: "否" },
            ]}
          />
        </Form.Item>
        <Form.Item name="remark" label="备注">
          <Input.TextArea rows={2} placeholder="备注（选填）" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

function DepartmentFormModal({
  mode,
  dept,
  companyId,
  siteId,
  departments,
  users,
  onClose,
  onSaved,
}: {
  mode: "create" | "edit";
  dept?: DepartmentItem;
  companyId: number;
  siteId: number;
  departments: DepartmentItem[];
  users: UserListItem[];
  onClose: () => void;
  onSaved: (saved: DepartmentItem) => void;
}) {
  const [form] = Form.useForm();
  const [isSaving, setIsSaving] = useState(false);

  async function handleSubmit() {
    const values = await form.validateFields();
    setIsSaving(true);
    try {
      const leaderUser = users.find((u) => u.id === Number(values.leaderId));
      const payload = {
        companyId,
        siteId,
        name: values.name.trim(),
        parentId: values.parentId ? Number(values.parentId) : undefined,
        leader: leaderUser?.realName || values.leader?.trim() || undefined,
        leaderId: values.leaderId ? Number(values.leaderId) : undefined,
        phone: values.phone?.trim() || undefined,
        sort: values.sort ?? 0,
        status: values.status,
        remark: values.remark?.trim() || undefined,
      };
      const saved =
        mode === "create"
          ? await createDepartment(payload)
          : await updateDepartment(dept!.id, payload);
      onSaved(saved);
    } catch (err) {
      if (err && typeof err === "object" && "errorFields" in err) return;
      form.setFields([
        {
          name: "name",
          errors: [err instanceof Error ? err.message : "保存失败"],
        },
      ]);
    } finally {
      setIsSaving(false);
    }
  }

  const parentOptions = departments
    .filter((d) => d.companyId === companyId && d.siteId === siteId && d.id !== dept?.id)
    .map((d) => ({ value: String(d.id), label: d.name }));

  const userOptions = users.map((u) => ({
    value: String(u.id),
    label: u.realName + (u.username ? ` (${u.username})` : ""),
  }));

  return (
    <Modal
      open
      title={mode === "create" ? "新增部门" : "编辑部门"}
      onCancel={onClose}
      width={540}
      footer={
        <div className="d-flex gap-2 justify-content-end">
          <Button onClick={onClose}>取消</Button>
          <PermissionControl permission={mode === "create" ? "auth:department:create" : "auth:department:update"}>
            <Button type="primary" loading={isSaving} onClick={handleSubmit}>
              确认保存
            </Button>
          </PermissionControl>
        </div>
      }
    >
      <Form
        form={form}
        layout="vertical"
        initialValues={{
          name: dept?.name ?? "",
          parentId: dept?.parentId?.toString() ?? undefined,
          leaderId: dept?.leaderId?.toString() ?? undefined,
          leader: dept?.leader ?? "",
          phone: dept?.phone ?? "",
          sort: dept?.sort ?? 0,
          status: dept?.status ?? "ACTIVE",
          remark: dept?.remark ?? "",
        }}
      >
        <Form.Item
          name="name"
          label="部门名称"
          rules={[{ required: true, message: "部门名称不能为空" }]}
        >
          <Input placeholder="请输入部门名称" />
        </Form.Item>
        <Row gutter={16}>
          <Col xs={24} md={12}>
            <Form.Item name="parentId" label="上级部门">
              <Select
                placeholder="无（一级部门）"
                allowClear
                options={parentOptions}
              />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="leaderId" label="部门负责人">
              <Select
                placeholder="请选择负责人"
                allowClear
                options={userOptions}
              />
            </Form.Item>
          </Col>
          <Col xs={24} md={12}>
            <Form.Item name="phone" label="联系电话">
              <Input placeholder="请输入联系电话" />
            </Form.Item>
          </Col>
          <Col xs={24} md={6}>
            <Form.Item name="sort" label="排序">
              <InputNumber style={{ width: "100%" }} min={0} />
            </Form.Item>
          </Col>
          <Col xs={24} md={6}>
            <Form.Item name="status" label="状态">
              <Select
                searchMode="off"
                options={[
                  { value: "ACTIVE", label: "启用" },
                  { value: "DISABLED", label: "禁用" },
                ]}
              />
            </Form.Item>
          </Col>
        </Row>
        <Form.Item name="remark" label="备注">
          <Input.TextArea rows={2} placeholder="备注（选填）" />
        </Form.Item>
      </Form>
    </Modal>
  );
}

function DepartmentPage() {
  const navigate = useNavigate();
  const [messageApi, contextHolder] = message.useMessage();
  const [companies, setCompanies] = useState<CompanyItem[]>([]);
  const [sites, setSites] = useState<OrganizationSiteItem[]>([]);
  const [departments, setDepartments] = useState<DepartmentItem[]>([]);
  const [users, setUsers] = useState<UserListItem[]>([]);
  const [selectedCompanyId, setSelectedCompanyId] = useState<number>();
  const [selectedSiteId, setSelectedSiteId] = useState<number>();
  const [companyKeyword, setCompanyKeyword] = useState("");
  const [siteKeyword, setSiteKeyword] = useState("");
  const [deptKeyword, setDeptKeyword] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState("");
  const [companyModal, setCompanyModal] = useState<CompanyModalState>({
    type: "none",
  });
  const [siteModal, setSiteModal] = useState<SiteModalState>({ type: "none" });
  const [departmentModal, setDepartmentModal] = useState<DepartmentModalState>({
    type: "none",
  });
  const [isDeleting, setIsDeleting] = useState(false);
  const [expandedRowKeys, setExpandedRowKeys] = useState<Key[]>([]);

  useEffect(() => {
    async function loadData() {
      setIsLoading(true);
      setErrorMessage("");
      try {
        const [organizationData, userData] = await Promise.all([
          Promise.all([fetchCompanies(), fetchOrganizationSites({ page: 1, pageSize: 100 }), fetchDepartments()]),
          fetchUsers(),
        ]);
        setCompanies(organizationData[0]);
        setSites(organizationData[1].items);
        setDepartments(organizationData[2]);
        setUsers(userData.items);
        setSelectedCompanyId((current) => {
          if (
            current &&
            organizationData[0].some((item) => item.id === current)
          ) {
            return current;
          }
          return organizationData[0][0]?.id;
        });
      } catch (err) {
        setErrorMessage(err instanceof Error ? err.message : "数据加载失败");
      } finally {
        setIsLoading(false);
      }
    }
    loadData();
  }, []);

  const filteredCompanies = useMemo(() => {
    const keyword = companyKeyword.trim().toLowerCase();
    return companies.filter((item) => {
      if (!keyword) return true;
      return (
        item.name.toLowerCase().includes(keyword) ||
        (item.shortName ?? "").toLowerCase().includes(keyword)
      );
    });
  }, [companies, companyKeyword]);

  useEffect(() => {
    if (!selectedCompanyId && filteredCompanies.length > 0) {
      setSelectedCompanyId(filteredCompanies[0].id);
      return;
    }
    if (
      selectedCompanyId &&
      !companies.some((item) => item.id === selectedCompanyId)
    ) {
      setSelectedCompanyId(filteredCompanies[0]?.id);
    }
  }, [companies, filteredCompanies, selectedCompanyId]);

  const selectedCompany = companies.find(
    (item) => item.id === selectedCompanyId
  );

  const companySites = useMemo(() => {
    const keyword = siteKeyword.trim().toLowerCase();
    return sites.filter((item) => {
      if (selectedCompanyId == null || item.companyId !== selectedCompanyId) return false;
      if (!keyword) return true;
      return (
        item.siteName.toLowerCase().includes(keyword) ||
        item.siteCode.toLowerCase().includes(keyword) ||
        (item.address ?? "").toLowerCase().includes(keyword)
      );
    });
  }, [sites, selectedCompanyId, siteKeyword]);

  useEffect(() => {
    if (!selectedCompanyId) {
      setSelectedSiteId(undefined);
      return;
    }
    if (!selectedSiteId || !companySites.some((item) => item.id === selectedSiteId)) {
      setSelectedSiteId(companySites[0]?.id);
    }
  }, [companySites, selectedCompanyId, selectedSiteId]);

  const selectedSite = sites.find((item) => item.id === selectedSiteId);

  const companyDepartments = useMemo(() => {
    const keyword = deptKeyword.trim().toLowerCase();
    return departments.filter((item) => {
      if (
        selectedCompanyId == null ||
        selectedSiteId == null ||
        item.companyId !== selectedCompanyId ||
        item.siteId !== selectedSiteId
      ) {
        return false;
      }
      if (!keyword) return true;
      return (
        item.name.toLowerCase().includes(keyword) ||
        item.code.toLowerCase().includes(keyword) ||
        (item.leader ?? "").toLowerCase().includes(keyword)
      );
    });
  }, [departments, deptKeyword, selectedCompanyId, selectedSiteId]);

  const tree = useMemo(
    () => buildTree(companyDepartments),
    [companyDepartments]
  );

  useEffect(() => {
    setExpandedRowKeys(companyDepartments.map((item) => item.id));
  }, [companyDepartments]);

  const columns: TableColumnsType<DeptNode> = [
    {
      title: "部门名称",
      dataIndex: "name",
      width: 260,
      render: (value: string) => (
        <div className="dept-tree-name">
          <i className="bi bi-diagram-3 dept-tree-icon" />
          <span>{value}</span>
        </div>
      ),
    },
    {
      title: "编码",
      dataIndex: "code",
      width: 160,
      render: (value: string) => <span className="text-muted">{value}</span>,
    },
    {
      title: "负责人",
      dataIndex: "leader",
      width: 150,
      render: (_, record) => (
        <UserProfilePopover userId={record.leaderId} name={record.leader} />
      ),
    },
    {
      title: "联系电话",
      dataIndex: "phone",
      width: 150,
      render: (value?: string) => value ?? "-",
    },
    { title: "排序", dataIndex: "sort", width: 90 },
    {
      title: "状态",
      dataIndex: "status",
      width: 100,
      render: (value: string) => (
        <StatusTag
          variant={value === "ACTIVE" ? "success" : "warning"}
          label={value === "ACTIVE" ? "启用" : "禁用"}
        />
      ),
    },
    {
      title: "操作",
      key: "actions",
      width: 240,
      fixed: "right",
      render: (_, node) => (
        <div className="prototype-table-actions">
          <PermissionControl permission="auth:department:create">
            <Button
              size="small"
              color="default"
              variant="filled"
              icon={<i className="bi bi-plus" />}
              onClick={() =>
                setDepartmentModal({
                  type: "create",
                  companyId: node.companyId,
                  siteId: node.siteId,
                  parentId: node.id,
                })
              }
            >
              子部门
            </Button>
          </PermissionControl>
          <PermissionControl permission="auth:department:update">
            <Button
              size="small"
              color="default"
              variant="filled"
              onClick={() => setDepartmentModal({ type: "edit", dept: node })}
            >
              编辑
            </Button>
          </PermissionControl>
          <PermissionControl permission="auth:department:delete">
            <Button
              size="small"
              color="danger"
              variant="filled"
              onClick={() => setDepartmentModal({ type: "delete", dept: node })}
            >
              删除
            </Button>
          </PermissionControl>
        </div>
      ),
    },
  ];

  function handleCompanySaved(saved: CompanyItem) {
    setCompanies((prev) => {
      const index = prev.findIndex((item) => item.id === saved.id);
      if (index >= 0) {
        const next = [...prev];
        next[index] = saved;
        return next;
      }
      return [...prev, saved].sort((a, b) => a.name.localeCompare(b.name));
    });
    setSelectedCompanyId(saved.id);
    setCompanyModal({ type: "none" });
    messageApi.success(
      companyModal.type === "create" ? "公司创建成功" : "公司保存成功"
    );
  }

  function handleSiteSaved(saved: OrganizationSiteItem) {
    setSites((prev) => {
      const index = prev.findIndex((item) => item.id === saved.id);
      if (index >= 0) {
        const next = [...prev];
        next[index] = saved;
        return next;
      }
      return [...prev, saved];
    });
    setSelectedSiteId(saved.id);
    setSiteModal({ type: "none" });
    messageApi.success(siteModal.type === "create" ? "站点创建成功" : "站点保存成功");
  }

  function handleDepartmentSaved(saved: DepartmentItem) {
    setDepartments((prev) => {
      const index = prev.findIndex((item) => item.id === saved.id);
      if (index >= 0) {
        const next = [...prev];
        next[index] = saved;
        return next;
      }
      return [...prev, saved];
    });
    setDepartmentModal({ type: "none" });
    messageApi.success(
      departmentModal.type === "create" ? "部门创建成功" : "部门保存成功"
    );
  }

  async function handleDeleteCompany() {
    if (companyModal.type !== "delete") return;
    setIsDeleting(true);
    try {
      await deleteCompany(companyModal.company.id);
      setCompanies((prev) =>
        prev.filter((item) => item.id !== companyModal.company.id)
      );
      setCompanyModal({ type: "none" });
      messageApi.success("公司已删除");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "删除失败");
      setCompanyModal({ type: "none" });
    } finally {
      setIsDeleting(false);
    }
  }

  async function handleDeleteDepartment() {
    if (departmentModal.type !== "delete") return;
    setIsDeleting(true);
    try {
      await deleteDepartment(departmentModal.dept.id);
      setDepartments((prev) =>
        prev.filter((item) => item.id !== departmentModal.dept.id)
      );
      setDepartmentModal({ type: "none" });
      messageApi.success("部门已删除");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "删除失败");
      setDepartmentModal({ type: "none" });
    } finally {
      setIsDeleting(false);
    }
  }

  async function handleDeleteSite() {
    if (siteModal.type !== "delete") return;
    setIsDeleting(true);
    try {
      await deleteOrganizationSite(siteModal.site.id);
      setSites((prev) => prev.filter((item) => item.id !== siteModal.site.id));
      setSiteModal({ type: "none" });
      messageApi.success("站点已删除");
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : "删除失败");
      setSiteModal({ type: "none" });
    } finally {
      setIsDeleting(false);
    }
  }

  const createInitialDept =
    departmentModal.type === "create" && departmentModal.parentId
      ? departments.find((item) => item.id === departmentModal.parentId)
      : undefined;

  return (
    <div className="prototype-page-shell">
      {contextHolder}
      <PageHeader
        title="组织管理"
        actions={
          <Space size={8} wrap>
            <PermissionControl permission="auth:post">
              <Button
                icon={<i className="bi bi-briefcase" />}
                onClick={() => navigate("/auth/posts")}
              >
                岗位管理
              </Button>
            </PermissionControl>
            <PermissionControl permission="auth:department:create">
              <Button
                type="primary"
                icon={<i className="bi bi-buildings" />}
                onClick={() => setCompanyModal({ type: "create" })}
              >
                新增公司
              </Button>
            </PermissionControl>
          </Space>
        }
      />

      {errorMessage ? (
        <div className="prototype-form-alert mb-3">{errorMessage}</div>
      ) : null}

      <div className="organization-layout">
        <section className="organization-company-panel prototype-table-card">
          <div className="organization-panel-header">
            <div>
              <div className="organization-panel-title">公司列表</div>
              <div className="organization-panel-subtitle">
                选择公司后查看并维护站点
              </div>
            </div>
            <PermissionControl permission="auth:department:create">
              <Button
                size="small"
                type="primary"
                icon={<i className="bi bi-plus-lg" />}
                onClick={() => setCompanyModal({ type: "create" })}
              >
                新增公司
              </Button>
            </PermissionControl>
          </div>

          <div className="organization-panel-search">
            <Input
              placeholder="搜索公司简称 / 全称"
              value={companyKeyword}
              onChange={(event) => setCompanyKeyword(event.target.value)}
              allowClear
            />
          </div>

          <List
            loading={isLoading}
            className="organization-company-list"
            dataSource={filteredCompanies}
            locale={{ emptyText: "暂无公司数据" }}
            renderItem={(item) => (
              <List.Item
                className={
                  item.id === selectedCompanyId
                    ? "organization-company-item active"
                    : "organization-company-item"
                }
                onClick={() => setSelectedCompanyId(item.id)}
              >
                <div className="organization-company-main">
                  <div className="organization-company-name">
                    {getCompanyDisplayName(item)}
                  </div>
                  <div className="organization-company-meta">
                    {item.name}
                  </div>
                </div>
                <StatusTag
                  variant={item.status === "ACTIVE" ? "success" : "warning"}
                  label={item.status === "ACTIVE" ? "启用" : "禁用"}
                />
              </List.Item>
            )}
          />

          {selectedCompany ? (
            <div className="organization-company-actions">
              <PermissionControl permission="auth:department:update">
                <Button
                  block
                  onClick={() =>
                    setCompanyModal({ type: "edit", company: selectedCompany })
                  }
                >
                  编辑公司
                </Button>
              </PermissionControl>
              <PermissionControl permission="auth:department:delete">
                <Button
                  block
                  danger
                  onClick={() =>
                    setCompanyModal({
                      type: "delete",
                      company: selectedCompany,
                    })
                  }
                >
                  删除公司
                </Button>
              </PermissionControl>
            </div>
          ) : null}
        </section>

        <section className="organization-site-panel prototype-table-card">
          <div className="organization-panel-header">
            <div>
              <div className="organization-panel-title">站点列表</div>
              <div className="organization-panel-subtitle">
                当前公司：{getCompanyDisplayName(selectedCompany)}
              </div>
            </div>
            {selectedCompanyId ? (
              <PermissionControl anyOf={["auth:site:create", "settings:site:create"]}>
                <Button
                  size="small"
                  type="primary"
                  icon={<i className="bi bi-plus-lg" />}
                  onClick={() => setSiteModal({ type: "create", companyId: selectedCompanyId })}
                >
                  新增站点
                </Button>
              </PermissionControl>
            ) : null}
          </div>

          <div className="organization-panel-search">
            <Input
              placeholder="搜索站点名称 / 编码 / 地址"
              value={siteKeyword}
              onChange={(event) => setSiteKeyword(event.target.value)}
              allowClear
              disabled={!selectedCompanyId}
            />
          </div>

          <List
            loading={isLoading}
            className="organization-company-list"
            dataSource={companySites}
            locale={{ emptyText: selectedCompanyId ? "暂无站点数据" : "请先选择公司" }}
            renderItem={(item) => (
              <List.Item
                className={item.id === selectedSiteId ? "organization-company-item active" : "organization-company-item"}
                onClick={() => setSelectedSiteId(item.id)}
              >
                <div className="organization-company-main">
                  <div className="organization-company-name">{item.siteName}</div>
                  <div className="organization-company-meta">
                    {item.siteCode}{item.address ? ` · ${item.address}` : ""}
                  </div>
                </div>
                <StatusTag
                  variant={item.status === "ACTIVE" ? "success" : "warning"}
                  label={item.status === "ACTIVE" ? "启用" : "禁用"}
                />
              </List.Item>
            )}
          />

          {selectedSite ? (
            <div className="organization-company-actions">
              <PermissionControl anyOf={["auth:site:update", "settings:site:update"]}>
                <Button block onClick={() => setSiteModal({ type: "edit", site: selectedSite })}>
                  编辑站点
                </Button>
              </PermissionControl>
              <PermissionControl anyOf={["auth:site:delete", "settings:site:delete"]}>
                <Button block danger onClick={() => setSiteModal({ type: "delete", site: selectedSite })}>
                  删除站点
                </Button>
              </PermissionControl>
            </div>
          ) : null}
        </section>

        <section className="organization-department-panel prototype-table-card">
          <div className="organization-panel-header organization-department-header">
            <div>
              <div className="organization-panel-title">部门树</div>
              <div className="organization-panel-subtitle">
                当前站点：{selectedSite?.siteName ?? "未选择站点"}
              </div>
            </div>
            <Space size={8} wrap>
              {selectedCompanyId && selectedSiteId ? (
                <>
                  <Button
                    onClick={() =>
                      setExpandedRowKeys(companyDepartments.map((item) => item.id))
                    }
                  >
                    展开全部
                  </Button>
                  <Button onClick={() => setExpandedRowKeys([])}>收起全部</Button>
                  <PermissionControl permission="auth:department:create">
                    <Button
                      type="primary"
                      icon={<i className="bi bi-plus-lg" />}
                      onClick={() =>
                        setDepartmentModal({
                          type: "create",
                          companyId: selectedCompanyId,
                          siteId: selectedSiteId,
                        })
                      }
                    >
                      新增一级部门
                    </Button>
                  </PermissionControl>
                </>
              ) : null}
            </Space>
          </div>

          <div className="organization-toolbar">
            <Input
              placeholder="搜索部门名称 / 编码 / 负责人"
              value={deptKeyword}
              onChange={(event) => setDeptKeyword(event.target.value)}
              allowClear
              disabled={!selectedSiteId}
            />
          </div>

          <DataTable<DeptNode>
            className="prototype-ant-table prototype-dept-table"
            rowKey="id"
            columns={columns}
            dataSource={tree}
            loading={isLoading}
            pagination={false}
            scroll={{ x: 1120 }}
            expandable={{
              expandedRowKeys,
              onExpandedRowsChange: (keys) => setExpandedRowKeys([...keys]),
            }}
            locale={{
              emptyText: selectedSiteId ? "暂无部门数据" : "请先选择站点",
            }}
          />
        </section>
      </div>

      {(companyModal.type === "create" || companyModal.type === "edit") && (
        <CompanyFormModal
          mode={companyModal.type}
          company={
            companyModal.type === "edit" ? companyModal.company : undefined
          }
          onClose={() => setCompanyModal({ type: "none" })}
          onSaved={handleCompanySaved}
        />
      )}

      {(departmentModal.type === "create" || departmentModal.type === "edit") &&
      selectedCompanyId != null ? (
        <DepartmentFormModal
          mode={departmentModal.type}
          dept={
            departmentModal.type === "edit"
              ? departmentModal.dept
              : createInitialDept
              ? ({
                  ...createInitialDept,
                  id: 0,
                  name: "",
                  code: "",
                  parentId: departmentModal.parentId,
                } as DepartmentItem)
              : undefined
          }
          companyId={
            departmentModal.type === "edit"
              ? departmentModal.dept.companyId
              : departmentModal.companyId
          }
          siteId={
            departmentModal.type === "edit"
              ? departmentModal.dept.siteId
              : departmentModal.siteId
          }
          departments={departments}
          users={users}
          onClose={() => setDepartmentModal({ type: "none" })}
          onSaved={handleDepartmentSaved}
        />
      ) : null}

      {(siteModal.type === "create" || siteModal.type === "edit") && selectedCompanyId != null ? (
        <SiteFormModal
          mode={siteModal.type}
          companyId={siteModal.type === "edit" ? siteModal.site.companyId : siteModal.companyId}
          site={siteModal.type === "edit" ? siteModal.site : undefined}
          onClose={() => setSiteModal({ type: "none" })}
          onSaved={handleSiteSaved}
        />
      ) : null}

      <Modal
        open={companyModal.type === "delete"}
        title="删除公司"
        onCancel={() => setCompanyModal({ type: "none" })}
        width={420}
        footer={
          <div className="d-flex gap-2 justify-content-end">
            <Button onClick={() => setCompanyModal({ type: "none" })}>
              取消
            </Button>
            <PermissionControl permission="auth:department:delete">
              <Button
                danger
                type="primary"
                loading={isDeleting}
                onClick={handleDeleteCompany}
              >
                确认删除
              </Button>
            </PermissionControl>
          </div>
        }
      >
        {companyModal.type === "delete" ? (
          <div style={{ fontSize: 14, color: "#374151" }}>
            确认删除公司 <strong>「{companyModal.company.name}」</strong>
            ？请确保该公司下无部门。
          </div>
        ) : null}
      </Modal>

      <Modal
        open={departmentModal.type === "delete"}
        title="删除部门"
        onCancel={() => setDepartmentModal({ type: "none" })}
        width={420}
        footer={
          <div className="d-flex gap-2 justify-content-end">
            <Button onClick={() => setDepartmentModal({ type: "none" })}>
              取消
            </Button>
            <PermissionControl permission="auth:department:delete">
              <Button
                danger
                type="primary"
                loading={isDeleting}
                onClick={handleDeleteDepartment}
              >
                确认删除
              </Button>
            </PermissionControl>
          </div>
        }
      >
        {departmentModal.type === "delete" ? (
          <div style={{ fontSize: 14, color: "#374151" }}>
            确认删除部门 <strong>「{departmentModal.dept.name}」</strong>
            ？请确保该部门下无子部门及用户。
          </div>
        ) : null}
      </Modal>

      <Modal
        open={siteModal.type === "delete"}
        title="删除站点"
        onCancel={() => setSiteModal({ type: "none" })}
        width={420}
        footer={
          <div className="d-flex gap-2 justify-content-end">
            <Button onClick={() => setSiteModal({ type: "none" })}>取消</Button>
            <PermissionControl anyOf={["auth:site:delete", "settings:site:delete"]}>
              <Button danger type="primary" loading={isDeleting} onClick={handleDeleteSite}>
                确认删除
              </Button>
            </PermissionControl>
          </div>
        }
      >
        {siteModal.type === "delete" ? (
          <div style={{ fontSize: 14, color: "#374151" }}>
            确认删除站点 <strong>「{siteModal.site.siteName}」</strong>
            ？请确保该站点下无部门、排课及成交订单。
          </div>
        ) : null}
      </Modal>
    </div>
  );
}

export default DepartmentPage;
