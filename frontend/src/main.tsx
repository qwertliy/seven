import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { StyleProvider } from "@ant-design/cssinjs";
import { ConfigProvider } from "antd";
import dayjs from "dayjs";
import zhCN from "antd/locale/zh_CN";
import "dayjs/locale/zh-cn";
// import "bootstrap/dist/css/bootstrap.min.css";
import "bootstrap-icons/font/bootstrap-icons.css";
import App from "./App";
import "./index.css";

dayjs.locale("zh-cn");

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <StyleProvider layer>
        <ConfigProvider
          locale={zhCN}
          theme={{
            token: {
              colorPrimary: "#4a90e2",
              colorSuccess: "#10b981",
              colorWarning: "#f59e0b",
              colorError: "#ef4444",
              colorTextBase: "#1a1f36",
              colorBorder: "#e5e7eb",
              colorBgLayout: "#f5f7fa",
              borderRadius: 6,
              borderRadiusSM: 4,
              fontSize: 14,
              fontFamily:
                "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
            },
            components: {
              Button: {
                paddingInlineSM: 12,
                controlHeightSM: 28,
                contentFontSizeSM: 12,
              },
            },
          }}
        >
          <App />
        </ConfigProvider>
      </StyleProvider>
    </BrowserRouter>
  </StrictMode>,
);
