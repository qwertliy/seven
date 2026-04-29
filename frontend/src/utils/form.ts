import type { KeyboardEvent } from "react";

export function submitOnEnter(handler: () => void | Promise<void>) {
  return (event: KeyboardEvent<HTMLElement>) => {
    if (!shouldSubmitOnEnter(event)) {
      return;
    }
    event.preventDefault();
    void handler();
  };
}

export function shouldSubmitOnEnter(event: KeyboardEvent<HTMLElement>) {
  if (event.key !== "Enter" || event.shiftKey || event.ctrlKey || event.metaKey || event.altKey) {
    return false;
  }
  if (event.nativeEvent.isComposing) {
    return false;
  }
  const target = event.target as HTMLElement | null;
  if (!target) {
    return true;
  }
  if (target.isContentEditable) {
    return false;
  }
  if (target.closest("textarea, .ant-select, .ant-picker")) {
    return false;
  }
  return true;
}
