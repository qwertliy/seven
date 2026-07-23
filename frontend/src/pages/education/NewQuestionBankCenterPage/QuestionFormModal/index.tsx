import { useEffect, useState } from "react";
import { Button, Form, Input, InputNumber, Modal, Switch, message, type FormInstance } from "antd";
import { Plus, Trash2 } from "lucide-react";
import Select from "@/components/Select";
import { newQuestionBankApi, type Entity } from "@/api/newQuestionBank";

type QuestionFormValues = {
  subjectId?: number;
  chapterId?: number;
  questionType?: string;
  title?: string;
  coverUrl?: string;
  score?: number;
  correctAnswer?: string;
  analysis?: string;
  difficulty?: number;
  isSprint?: boolean;
  isExamEnabled?: boolean;
  status?: string;
  remark?: string;
  options?: Array<{ optionKey?: string; optionContent?: string; sort?: number; isCorrect?: boolean }>;
};

const QUESTION_TYPE_OPTIONS = [
  { label: "单选题", value: "SINGLE" },
  { label: "多选题", value: "MULTIPLE" },
  { label: "判断题", value: "JUDGE" },
  { label: "简答题", value: "ANSWER" },
];

const STATUS_OPTIONS = [
  { label: "启用", value: "ACTIVE" },
  { label: "停用", value: "DISABLED" },
];

const defaultOptions = () => [
  { optionKey: "A", optionContent: "", sort: 0, isCorrect: false },
  { optionKey: "B", optionContent: "", sort: 1, isCorrect: false },
];

/** Keep the chapter value valid whenever its parent subject changes. */
function useChapterOptions(form: FormInstance<QuestionFormValues>, open: boolean) {
  const subjectId = Form.useWatch("subjectId", form);
  const [subjects, setSubjects] = useState<Entity[]>([]);
  const [chapters, setChapters] = useState<Entity[]>([]);

  useEffect(() => {
    if (!open) return;
    void newQuestionBankApi.list<Entity>("subjects", { page: 1, pageSize: 100, activeOnly: true })
      .then((data) => setSubjects(data.items))
      .catch(() => message.error("加载科目失败"));
  }, [open]);

  useEffect(() => {
    if (!subjectId) {
      setChapters([]);
      form.setFieldValue("chapterId", undefined);
      return;
    }
    void newQuestionBankApi.list<Entity>("chapters", { subjectId, page: 1, pageSize: 100, activeOnly: true })
      .then((data) => {
        setChapters(data.items);
        const selectedChapterId = form.getFieldValue("chapterId");
        if (!data.items.some((item) => item.id === selectedChapterId)) {
          form.setFieldValue("chapterId", data.items[0]?.id);
        }
      })
      .catch(() => message.error("加载章节失败"));
  }, [form, subjectId]);

  return { subjectId, subjects, chapters };
}

/** Render the new-question editor with the established practice-question form layout. */
function QuestionFormModal({ open, initialValue, defaultValue, onClose, onSaved }: { open: boolean; initialValue: Entity | null; defaultValue?: Partial<QuestionFormValues>; onClose: () => void; onSaved: () => void }) {
  const [form] = Form.useForm<QuestionFormValues>();
  const [saving, setSaving] = useState(false);
  const questionType = Form.useWatch("questionType", form);
  const { subjectId, subjects, chapters } = useChapterOptions(form, open);

  useEffect(() => {
    if (!open) return;
    if (initialValue) {
      const options = Array.isArray(initialValue.options) ? initialValue.options : [];
      form.setFieldsValue({
        ...initialValue,
        options: options.length ? options : defaultOptions(),
      });
      return;
    }
    form.resetFields();
    form.setFieldsValue({
      questionType: "SINGLE",
      isSprint: false,
      isExamEnabled: true,
      status: "ACTIVE",
      options: defaultOptions(),
      ...defaultValue,
    });
  }, [form, initialValue, open]);

  useEffect(() => {
    if (questionType !== "JUDGE") return;
    const options = form.getFieldValue("options") ?? [];
    if (options.length < 2) {
      form.setFieldValue("options", [
        { optionKey: "A", optionContent: "正确", sort: 0, isCorrect: false },
        { optionKey: "B", optionContent: "错误", sort: 1, isCorrect: false },
      ]);
    }
  }, [form, questionType]);

  const save = async () => {
    try {
      const values = await form.validateFields();
      const options = (values.options ?? [])
        .filter((option) => option.optionContent?.trim())
        .map((option, index) => ({
          optionKey: option.optionKey?.trim() || String.fromCharCode(65 + index),
          optionContent: option.optionContent?.trim() ?? "",
          sort: option.sort ?? index,
          isCorrect: option.isCorrect ?? false,
        }));
      setSaving(true);
      const payload = { ...values, title: values.title?.trim(), coverUrl: values.coverUrl?.trim() || undefined, correctAnswer: values.correctAnswer?.trim() || undefined, analysis: values.analysis?.trim() || undefined, options };
      if (initialValue) {
        await newQuestionBankApi.update("questions", initialValue.id, payload);
        message.success("题目已更新");
      } else {
        await newQuestionBankApi.create("questions", payload);
        message.success("题目已创建");
      }
      onSaved();
    } catch (error) {
      if (error && typeof error === "object" && "errorFields" in error) return;
      message.error(error instanceof Error ? error.message : "保存失败");
    } finally {
      setSaving(false);
    }
  };

  return <Modal open={open} title={initialValue ? "编辑题目" : "新增题目"} width={980} onCancel={onClose} destroyOnHidden footer={<div className="flex justify-end gap-2"><Button onClick={onClose}>取消</Button><Button type="primary" loading={saving} onClick={() => void save()}>保存</Button></div>}>
    <Form form={form} layout="vertical">
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Form.Item name="subjectId" label="科目" rules={[{ required: true, message: "请选择科目" }]}>
          <Select options={subjects.map((item) => ({ label: String(item.subjectName), value: item.id }))} placeholder="请选择科目" searchMode="local" />
        </Form.Item>
        <Form.Item name="chapterId" label="章节" rules={[{ required: true, message: "请选择章节" }]}>
          <Select options={chapters.map((item) => ({ label: String(item.chapterName), value: item.id }))} placeholder="请选择章节" searchMode="local" disabled={!subjectId} />
        </Form.Item>
        <Form.Item name="questionType" label="题型" rules={[{ required: true, message: "请选择题型" }]}>
          <Select options={QUESTION_TYPE_OPTIONS} placeholder="请选择题型" searchMode="off" />
        </Form.Item>
      </div>

      <Form.Item name="title" label="题目内容" rules={[{ required: true, message: "请输入题目内容" }, { max: 3000, message: "题目内容不能超过 3000 个字符" }]}>
        <Input.TextArea rows={4} placeholder="请输入题干" />
      </Form.Item>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <Form.Item name="coverUrl" label="题目图片URL"><Input placeholder="可直接填写七牛云图片地址" /></Form.Item>
        <Form.Item name="correctAnswer" label="正确答案"><Input placeholder="例如：A,B 或文字答案" /></Form.Item>
        <Form.Item name="score" label="分值"><InputNumber className="w-full" min={0} step={1} /></Form.Item>
        <Form.Item name="difficulty" label="难度"><InputNumber className="w-full" min={1} max={5} /></Form.Item>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <Form.Item name="isSprint" label="考前冲刺" valuePropName="checked"><Switch /></Form.Item>
        <Form.Item name="isExamEnabled" label="模拟考试可用" valuePropName="checked"><Switch /></Form.Item>
        <Form.Item name="status" label="状态"><Select options={STATUS_OPTIONS} searchMode="off" /></Form.Item>
      </div>

      <Form.Item name="analysis" label="答案解析"><Input.TextArea rows={3} placeholder="请输入答案解析" /></Form.Item>
      <Form.Item name="remark" label="备注"><Input.TextArea rows={2} placeholder="可选" /></Form.Item>

      <Form.List name="options">{(fields, { add, remove }) => <div className="space-y-3">
        <div className="flex items-center justify-between"><div className="text-sm font-medium text-slate-700">题目选项</div><Button size="small" icon={<Plus size={14} />} onClick={() => add({ optionKey: String.fromCharCode(65 + fields.length), sort: fields.length, isCorrect: false })}>新增选项</Button></div>
        {fields.map((field, index) => <div key={field.key} className="grid grid-cols-1 gap-2 rounded-[8px] border border-slate-200 p-3 sm:grid-cols-12">
          <Form.Item className="mb-0 sm:col-span-2" name={[field.name, "optionKey"]} label="选项" rules={[{ required: true, message: "请输入选项" }]}><Input placeholder={String.fromCharCode(65 + index)} /></Form.Item>
          <Form.Item className="mb-0 sm:col-span-5" name={[field.name, "optionContent"]} label="内容" rules={[{ required: true, message: "请输入选项内容" }]}><Input placeholder="选项内容" /></Form.Item>
          <Form.Item className="mb-0 sm:col-span-2" name={[field.name, "sort"]} label="排序"><InputNumber className="w-full" min={0} /></Form.Item>
          <Form.Item className="mb-0 sm:col-span-2" name={[field.name, "isCorrect"]} label="正确" valuePropName="checked"><Switch /></Form.Item>
          <div className="flex items-end pb-1 sm:col-span-1"><Button type="text" color="danger" icon={<Trash2 size={16} />} aria-label={`删除选项 ${index + 1}`} onClick={() => remove(field.name)} /></div>
        </div>)}
      </div>}</Form.List>
    </Form>
  </Modal>;
}

export default QuestionFormModal;
