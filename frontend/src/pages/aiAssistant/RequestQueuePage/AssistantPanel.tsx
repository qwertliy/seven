import type { KeyboardEvent } from "react";
import { Button, Input } from "antd";
import { Bot, MapPin, MessageCircle, Send, X } from "lucide-react";
import { assistantCards, assistantTabs, type AssistantDatasetKey, type AssistantTabKey } from "./data";
import { ChatBubble } from "./components";
import type { ChatMessage } from "./types";

type AssistantPanelProps = {
  open: boolean;
  activeTab: AssistantTabKey;
  input: string;
  messages: ChatMessage[];
  onOpenChange: (open: boolean) => void;
  onActiveTabChange: (tab: AssistantTabKey) => void;
  onInputChange: (input: string) => void;
  onSend: () => void;
  onOpenDataset: (datasetKey: AssistantDatasetKey, title: string) => void;
};

/** 渲染右下角 AI 助理入口和受控对话面板。 */
function AssistantPanel({
  open,
  activeTab,
  input,
  messages,
  onOpenChange,
  onActiveTabChange,
  onInputChange,
  onSend,
  onOpenDataset,
}: AssistantPanelProps) {
  const handleComposerKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") {
      onSend();
    }
  };

  return (
    <>
      <button
        type="button"
        className={`ai-assistant-fab ${open ? "hidden" : "pulse"}`}
        onClick={() => onOpenChange(true)}
        aria-label="打开瀚联 AI 助理"
      >
        <MessageCircle size={30} />
        <span>4</span>
      </button>

      <aside className={`ai-assistant-panel ${open ? "open" : ""}`}>
        <header className="ai-assistant-header">
          <span className="ai-assistant-header-icon">
            <Bot size={20} />
          </span>
          <div className="min-w-0 flex-1">
            <h3>瀚联 AI 助理</h3>
            <p>教务、老师答疑、资料处理、后台流程</p>
          </div>
          <button
            type="button"
            className="ai-assistant-close"
            onClick={() => onOpenChange(false)}
            aria-label="关闭瀚联 AI 助理"
          >
            <X size={22} />
          </button>
        </header>

        <div className="ai-assistant-body">
          <div className="ai-assistant-tabs">
            {assistantTabs.map((item) => (
              <button
                key={item.key}
                type="button"
                className={item.key === activeTab ? "active" : ""}
                onClick={() => onActiveTabChange(item.key)}
              >
                {item.label}
              </button>
            ))}
          </div>

          <div className="ai-assistant-note">
            我只处理有限意图的受控请求：提问后会生成「AI建议卡」（意图 + 置信度 + 关联对象），你可以采纳并执行、转人工或拒绝，全部动作生成 AI 请求进入队列留痕。
          </div>

          <div className="ai-assistant-card-list">
            {assistantCards[activeTab].map((card) => (
              <button
                key={card.title}
                type="button"
                className="ai-assistant-card"
                onClick={() => onOpenDataset(card.datasetKey, card.title)}
              >
                <span className="ai-assistant-card-icon">{card.icon}</span>
                <span className="min-w-0 flex-1">
                  <strong>{card.title}</strong>
                  <small>{card.subtitle}</small>
                </span>
                <span className="ai-assistant-card-action">{card.action}</span>
              </button>
            ))}
          </div>

          <div className="ai-assistant-chat">
            {messages.map((item) => (
              <ChatBubble key={item.id} message={item} />
            ))}
          </div>
        </div>

        <footer className="ai-assistant-composer">
          <div className="ai-assistant-context">
            <MapPin size={14} />
            引用当前页对象：AI 请求队列
          </div>
          <div className="ai-assistant-input-row">
            <Input
              value={input}
              placeholder="输入问题或处理请求"
              onChange={(event) => onInputChange(event.target.value)}
              onKeyDown={handleComposerKeyDown}
            />
            <Button
              type="primary"
              className="ai-assistant-send"
              icon={<Send size={20} />}
              onClick={onSend}
              aria-label="发送消息"
            />
          </div>
        </footer>
      </aside>
    </>
  );
}

export default AssistantPanel;
