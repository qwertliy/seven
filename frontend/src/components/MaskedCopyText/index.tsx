import { useState, type ReactNode } from "react";
import { Tooltip, message } from "antd";

type MaskType = "phone" | "idCard";

type MaskedCopyTextProps = {
  value?: string | null;
  masked?: boolean;
  maskType?: MaskType;
  maskText?: (value: string) => string;
  emptyText?: string;
  prefix?: ReactNode;
  className?: string;
  textClassName?: string;
  tooltipTitle?: string;
  copySuccessMessage?: string;
  copyErrorMessage?: string;
  revealOnHover?: boolean;
};

function maskPhone(value: string) {
  return value.length >= 7 ? `${value.slice(0, 3)}****${value.slice(-4)}` : value;
}

function maskIdCard(value: string) {
  return value.length >= 8 ? `${value.slice(0, 4)}********${value.slice(-4)}` : value;
}

function defaultMaskValue(value: string, maskType?: MaskType) {
  if (maskType === "idCard") return maskIdCard(value);
  if (maskType === "phone") return maskPhone(value);
  return value;
}

/**
 * Display masked text while copying the original value on click.
 */
function MaskedCopyText({
  value,
  masked = false,
  maskType,
  maskText,
  emptyText = "-",
  prefix,
  className,
  textClassName,
  tooltipTitle = "点击复制",
  copySuccessMessage = "已复制",
  copyErrorMessage = "复制失败",
  revealOnHover = true,
}: MaskedCopyTextProps) {
  const [hovering, setHovering] = useState(false);
  const rawValue = (value || "").trim();
  const canCopy = Boolean(rawValue);
  const shouldReveal = canCopy && masked && revealOnHover && hovering;
  const maskedValue = canCopy ? maskText?.(rawValue) ?? defaultMaskValue(rawValue, maskType) : emptyText;
  const displayValue = canCopy ? (masked ? maskedValue : rawValue) : emptyText;
  const animatedReveal = canCopy && masked && revealOnHover;

  async function handleCopy() {
    if (!canCopy) return;
    try {
      await navigator.clipboard.writeText(rawValue);
      message.success(copySuccessMessage);
    } catch {
      message.error(copyErrorMessage);
    }
  }

  const content = (
    <span
      className={canCopy ? `cursor-pointer transition-colors duration-150 hover:text-blue-600 ${textClassName || ""}` : textClassName}
      role={canCopy ? "button" : undefined}
      tabIndex={canCopy ? 0 : undefined}
      onMouseEnter={canCopy && masked && revealOnHover ? () => setHovering(true) : undefined}
      onMouseLeave={canCopy && masked && revealOnHover ? () => setHovering(false) : undefined}
      onClick={canCopy ? async (event) => {
        event.stopPropagation();
        await handleCopy();
      } : undefined}
      onKeyDown={canCopy ? async (event) => {
        if (event.key !== "Enter" && event.key !== " ") return;
        event.preventDefault();
        event.stopPropagation();
        await handleCopy();
      } : undefined}
    >
      {animatedReveal ? (
        <span className="relative inline-grid align-baseline">
          <span
            className={`col-start-1 row-start-1 transition-all duration-150 ease-out motion-reduce:transition-none ${
              shouldReveal ? "-translate-y-0.5 opacity-0" : "translate-y-0 opacity-100"
            }`}
            aria-hidden={shouldReveal}
          >
            {prefix}{maskedValue}
          </span>
          <span
            className={`col-start-1 row-start-1 transition-all duration-150 ease-out motion-reduce:transition-none ${
              shouldReveal ? "translate-y-0 opacity-100" : "translate-y-0.5 opacity-0"
            }`}
            aria-hidden={!shouldReveal}
          >
            {prefix}{rawValue}
          </span>
        </span>
      ) : (
        <>
          {prefix}{displayValue}
        </>
      )}
    </span>
  );

  return (
    <span className={`inline-flex items-center ${className || ""}`}>
      {canCopy ? <Tooltip title={tooltipTitle}>{content}</Tooltip> : content}
    </span>
  );
}

export default MaskedCopyText;
