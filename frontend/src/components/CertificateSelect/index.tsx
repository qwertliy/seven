import { useEffect, useState } from "react";
import { message } from "antd";
import { fetchCertificateOptions } from "@/api/certificates";
import Select, { type AppSelectProps } from "@/components/Select";

type CertificateSelectProps = Omit<AppSelectProps<number | number[]>, "options">;

/**
 * 统一证书选择器，表单值使用证书 ID。
 */
function CertificateSelect({
  placeholder = "请选择证书",
  allowClear = true,
  ...props
}: CertificateSelectProps) {
  const [messageApi, contextHolder] = message.useMessage();
  const [options, setOptions] = useState<
    Array<{ label: string; value: number }>
  >([]);

  useEffect(() => {
    let alive = true;
    fetchCertificateOptions()
      .then((items) => {
        if (!alive) return;
        setOptions(
          items.map((item) => ({ label: item.certificateName, value: item.id }))
        );
      })
      .catch((error) => {
        messageApi.error(
          error instanceof Error ? error.message : "加载证书选项失败"
        );
      });
    return () => {
      alive = false;
    };
  }, [messageApi]);

  return (
    <>
      {contextHolder}
      <Select<number | number[]>
        {...props}
        allowClear={allowClear}
        options={options}
        placeholder={placeholder}
      />
    </>
  );
}

export default CertificateSelect;
