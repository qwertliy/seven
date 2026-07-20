import { Button, DatePicker } from "antd";
import dayjs, { type Dayjs } from "dayjs";
import "@/styles/common.css";

export type ApplicationDateRangeValue = [Dayjs | null, Dayjs | null] | null;

const APPLICATION_DATE_OPTIONS = [
  { key: "today", label: "今日" },
  { key: "week", label: "本周" },
  { key: "month", label: "本月" },
  { key: "quarter", label: "本季度" },
  { key: "year", label: "今年" },
] as const;

export type ApplicationDateShortcutKey = (typeof APPLICATION_DATE_OPTIONS)[number]["key"];
export type ApplicationDateRangeKey = "all" | ApplicationDateShortcutKey | undefined;

export function applicationDateRangeFor(key: ApplicationDateShortcutKey): ApplicationDateRangeValue {
  const now = dayjs();
  if (key === "today") return [now.startOf("day"), now.endOf("day")];
  if (key === "week") {
    const start = now.startOf("day").subtract((now.day() + 6) % 7, "day");
    return [start, start.add(6, "day").endOf("day")];
  }
  if (key === "month") return [now.startOf("month"), now.endOf("month")];
  if (key === "quarter") {
    const quarterStartMonth = Math.floor(now.month() / 3) * 3;
    const start = now.month(quarterStartMonth).startOf("month");
    return [start, start.add(2, "month").endOf("month")];
  }
  return [now.startOf("year"), now.endOf("year")];
}

type ApplicationDateShortcutBarProps = {
  rangeKey: ApplicationDateRangeKey;
  range: ApplicationDateRangeValue;
  startPlaceholder?: string;
  endPlaceholder?: string;
  onRangeKeyChange: (key: ApplicationDateRangeKey) => void;
  onRangeChange: (range: ApplicationDateRangeValue) => void;
  onSearch: (range?: ApplicationDateRangeValue) => void;
  onReset: () => void;
};

function ApplicationDateShortcutBar({
  rangeKey,
  range,
  startPlaceholder = "申请开始",
  endPlaceholder = "申请结束",
  onRangeKeyChange,
  onRangeChange,
  onSearch,
  onReset,
}: ApplicationDateShortcutBarProps) {
  const applyAll = () => {
    onRangeKeyChange("all");
    onRangeChange(null);
    onSearch(null);
  };

  const applyShortcut = (key: ApplicationDateShortcutKey) => {
    const nextRange = applicationDateRangeFor(key);
    onRangeKeyChange(key);
    onRangeChange(nextRange);
    onSearch(nextRange);
  };

  return (
    <div className="crm-created-shortcut-bar">
      <div className="flex flex-wrap gap-2">
        <Button size="small" type={rangeKey === "all" ? "primary" : "default"} onClick={applyAll}>
          全部
        </Button>
        {APPLICATION_DATE_OPTIONS.map((option) => (
          <Button
            key={option.key}
            size="small"
            type={rangeKey === option.key ? "primary" : "default"}
            onClick={() => applyShortcut(option.key)}
          >
            {option.label}
          </Button>
        ))}
      </div>
      <DatePicker.RangePicker
        className="crm-created-range-picker"
        value={range}
        onChange={(value) => {
          onRangeKeyChange(value ? undefined : "all");
          onRangeChange(value as ApplicationDateRangeValue);
        }}
        placeholder={[startPlaceholder, endPlaceholder]}
      />
      <div className="crm-created-shortcut-actions">
        <Button type="primary" onClick={() => onSearch(range)}>查询</Button>
        <Button onClick={onReset}>重置</Button>
      </div>
    </div>
  );
}

export default ApplicationDateShortcutBar;
