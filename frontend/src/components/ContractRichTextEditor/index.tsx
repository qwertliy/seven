import { useEffect, useRef } from "react";
import { Button, Tooltip, message } from "antd";
import { Bold, Eraser, Heading1, Heading2, ListOrdered, Pilcrow, Underline } from "lucide-react";
import { uploadFileToQiniu } from "@/api/storage";
import "./index.css";

export type ContractVariable = {
  code: string;
  name: string;
  required?: boolean;
};

type ContractRichTextEditorProps = {
  value?: string;
  readonly?: boolean;
  variables: ContractVariable[];
  onChange?: (value: string) => void;
};

function runCommand(command: string, value?: string) {
  document.execCommand(command, false, value);
}

/**
 * Render an A4 contract editor that accepts Word paste with page-like layout.
 */
function ContractRichTextEditor({
  value,
  readonly = false,
  variables,
  onChange,
}: ContractRichTextEditorProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const editorRef = useRef<HTMLDivElement | null>(null);
  const lastValueRef = useRef("");

  useEffect(() => {
    if (!editorRef.current) return;
    const next = value || "";
    if (next !== lastValueRef.current && next !== editorRef.current.innerHTML) {
      editorRef.current.innerHTML = next;
      lastValueRef.current = next;
    }
  }, [value]);

  const emitChange = () => {
    const html = editorRef.current?.innerHTML || "";
    lastValueRef.current = html;
    onChange?.(html);
  };

  const insertVariable = (code: string) => {
    if (readonly) return;
    editorRef.current?.focus();
    runCommand("insertHTML", `<span class="contract-variable-token">{{${code}}}</span>`);
    emitChange();
  };

  const insertPageBreak = () => {
    editorRef.current?.focus();
    runCommand("insertHTML", '<div class="contract-page-break"></div><p><br></p>');
    emitChange();
  };

  const clearFormatting = () => {
    editorRef.current?.focus();
    runCommand("removeFormat");
    emitChange();
  };

  const uploadPastedImage = async (file: File) => {
    const asset = await uploadFileToQiniu(file, "contract/template-image", "PUBLIC");
    if (!asset.url) {
      throw new Error("图片上传成功但未返回访问地址");
    }
    return asset.url;
  };

  const handlePaste = (event: React.ClipboardEvent<HTMLDivElement>) => {
    const imageFiles = Array.from(event.clipboardData.files).filter((file) =>
      file.type.startsWith("image/")
    );
    if (!imageFiles.length) {
      window.setTimeout(emitChange, 0);
      return;
    }
    event.preventDefault();
    void Promise.all(imageFiles.map(uploadPastedImage))
      .then((urls) => {
        editorRef.current?.focus();
        runCommand(
          "insertHTML",
          urls.map((url) => `<p><img src="${url}" style="max-width:100%;" /></p>`).join("")
        );
        emitChange();
        messageApi.success("粘贴图片已上传");
      })
      .catch((error) => {
        messageApi.error(error instanceof Error ? error.message : "图片上传失败");
      });
  };

  return (
    <div className="contract-editor-shell">
      {contextHolder}
      {!readonly ? (
        <>
          <div className="contract-editor-toolbar">
            <Tooltip title="一级标题">
              <Button size="small" icon={<Heading1 size={14} />} onClick={() => runCommand("formatBlock", "h1")} />
            </Tooltip>
            <Tooltip title="二级标题">
              <Button size="small" icon={<Heading2 size={14} />} onClick={() => runCommand("formatBlock", "h2")} />
            </Tooltip>
            <Tooltip title="正文段落">
              <Button size="small" icon={<Pilcrow size={14} />} onClick={() => runCommand("formatBlock", "p")} />
            </Tooltip>
            <Tooltip title="加粗">
              <Button size="small" icon={<Bold size={14} />} onClick={() => runCommand("bold")} />
            </Tooltip>
            <Tooltip title="下划线">
              <Button size="small" icon={<Underline size={14} />} onClick={() => runCommand("underline")} />
            </Tooltip>
            <Tooltip title="编号列表">
              <Button size="small" icon={<ListOrdered size={14} />} onClick={() => runCommand("insertOrderedList")} />
            </Tooltip>
            <Tooltip title="插入分页符">
              <Button size="small" onClick={insertPageBreak}>
                分页
              </Button>
            </Tooltip>
            <Tooltip title="清除格式">
              <Button size="small" icon={<Eraser size={14} />} onClick={clearFormatting} />
            </Tooltip>
          </div>
          <div className="contract-editor-variable-bar">
            {variables.map((item) => (
              <Button
                key={item.code}
                size="small"
                color={item.required ? "primary" : "default"}
                variant="filled"
                onClick={() => insertVariable(item.code)}
              >
                {item.name}
              </Button>
            ))}
          </div>
        </>
      ) : null}
      <div className="contract-editor-canvas">
        <div
          ref={editorRef}
          className="contract-editor-page"
          contentEditable={!readonly}
          suppressContentEditableWarning
          onInput={emitChange}
          onBlur={emitChange}
          onPaste={handlePaste}
        />
      </div>
    </div>
  );
}

export default ContractRichTextEditor;
