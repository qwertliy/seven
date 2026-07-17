import type { ReactNode } from "react";

const STUDENT_ICON_NAMES = [
  "service",
  "serviceCenter",
  "order",
  "material",
  "booking",
  "invoice",
  "profile",
  "privacy",
  "contact",
  "user",
  "fire",
  "auth",
  "identity",
  "education",
  "photo",
  "form",
  "file",
  "image",
  "date",
] as const;

export type StudentIconName = (typeof STUDENT_ICON_NAMES)[number];

type StudentIconProps = {
  name: StudentIconName;
  className?: string;
};

const iconStrokeProps = {
  fill: "none",
  stroke: "currentColor",
  strokeLinecap: "round",
  strokeLinejoin: "round",
  strokeWidth: 1.8,
} as const;

function renderIconContent(name: StudentIconName): ReactNode {
  switch (name) {
    case "service":
      return (
        <>
          <path d="M5 9.4 12 5l7 4.4v6.1c0 2.05-1.68 3.7-3.75 3.7h-6.5C6.68 19.2 5 17.55 5 15.5V9.4Z" {...iconStrokeProps} />
          <path d="M9 13.1h6M9 16h4.15" {...iconStrokeProps} />
        </>
      );
    case "serviceCenter":
      return (
        <>
          <path d="m4.5 8.05 7.5-4 7.5 4-7.5 4-7.5-4Z" {...iconStrokeProps} />
          <path d="M4.5 8.05v7.9l7.5 4 7.5-4v-7.9" {...iconStrokeProps} />
          <path d="M12 12.05v7.9M8.25 6.05l7.5 4" {...iconStrokeProps} />
        </>
      );
    case "material":
      return (
        <>
          <path d="M8.8 4.6h6.4M9 3h6l.7 2.6H8.3L9 3Z" {...iconStrokeProps} />
          <path d="M6.35 5.1h11.3c.9 0 1.6.72 1.6 1.6v12.15c0 .9-.7 1.6-1.6 1.6H6.35c-.9 0-1.6-.7-1.6-1.6V6.7c0-.88.7-1.6 1.6-1.6Z" {...iconStrokeProps} />
          <path d="m8.3 13 2.2 2.2 5.15-5.4" {...iconStrokeProps} />
        </>
      );
    case "order":
      return (
        <>
          <path d="M6.35 3.8h11.3c.85 0 1.55.7 1.55 1.55v13.3c0 .85-.7 1.55-1.55 1.55H6.35c-.85 0-1.55-.7-1.55-1.55V5.35c0-.85.7-1.55 1.55-1.55Z" {...iconStrokeProps} />
          <path d="M8.35 8.25h7.3M8.35 12h7.3M8.35 15.75h4.55" {...iconStrokeProps} />
          <path d="M16.05 15.55h.1" {...iconStrokeProps} />
        </>
      );
    case "booking":
      return (
        <>
          <path d="M6.1 5.2h11.8c.9 0 1.6.7 1.6 1.6v11.1c0 .9-.7 1.6-1.6 1.6H6.1c-.9 0-1.6-.7-1.6-1.6V6.8c0-.9.7-1.6 1.6-1.6Z" {...iconStrokeProps} />
          <path d="M8.2 3.8v3M15.8 3.8v3M4.8 9.35h14.4" {...iconStrokeProps} />
          <path d="M8.1 13h3.6M8.1 16.15h6.5" {...iconStrokeProps} />
        </>
      );
    case "invoice":
      return (
        <>
          <path d="M6.2 3.8h11.6v16.4l-2.25-1.35-2.25 1.35-2.25-1.35-2.25 1.35-2.6-1.5V3.8Z" {...iconStrokeProps} />
          <path d="M9 8.3h6M9 11.8h6M9 15.2h3.7" {...iconStrokeProps} />
        </>
      );
    case "profile":
      return (
        <>
          <path d="M4.5 6.4c0-.92.73-1.65 1.65-1.65h11.7c.92 0 1.65.73 1.65 1.65v11.2c0 .92-.73 1.65-1.65 1.65H6.15c-.92 0-1.65-.73-1.65-1.65V6.4Z" {...iconStrokeProps} />
          <path d="M8.1 15.45c.6-1.35 1.8-2.1 3.05-2.1s2.45.75 3.05 2.1M11.15 10.9a1.85 1.85 0 1 0 0-3.7 1.85 1.85 0 0 0 0 3.7ZM15.75 8.2h1.25M15.75 11.25h1.25" {...iconStrokeProps} />
        </>
      );
    case "privacy":
      return (
        <>
          <path d="M7.2 10.35V8.25a4.8 4.8 0 0 1 9.6 0v2.1" {...iconStrokeProps} />
          <path d="M6.4 10.25h11.2c.85 0 1.55.7 1.55 1.55v6.15c0 .85-.7 1.55-1.55 1.55H6.4c-.85 0-1.55-.7-1.55-1.55V11.8c0-.85.7-1.55 1.55-1.55Z" {...iconStrokeProps} />
          <path d="M12 14.25v2.1" {...iconStrokeProps} />
        </>
      );
    case "contact":
      return (
        <>
          <path d="M5.1 12.35a6.9 6.9 0 0 1 13.8 0v3.35" {...iconStrokeProps} />
          <path d="M5.1 12.25h2.1v4.45H5.1a1.35 1.35 0 0 1-1.35-1.35V13.6c0-.75.6-1.35 1.35-1.35ZM18.9 12.25h-2.1v4.45h2.1a1.35 1.35 0 0 0 1.35-1.35V13.6c0-.75-.6-1.35-1.35-1.35Z" {...iconStrokeProps} />
          <path d="M14.35 19.3h1.15c1.88 0 3.4-1.52 3.4-3.4" {...iconStrokeProps} />
        </>
      );
    case "user":
      return (
        <>
          <path d="M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18Z" {...iconStrokeProps} />
          <path d="M8.2 17.15c.72-1.72 2.15-2.65 3.8-2.65s3.08.93 3.8 2.65M12 11.7a2.45 2.45 0 1 0 0-4.9 2.45 2.45 0 0 0 0 4.9Z" {...iconStrokeProps} />
        </>
      );
    case "fire":
      return (
        <>
          <path d="M13.2 3.25c.35 2.35-.52 3.85-1.72 5.2-.92 1.03-1.88 2.02-1.88 3.7 0 .82.32 1.55.85 2.08-.05-1.6.8-2.72 1.78-3.62 1.73 1.23 2.72 2.75 2.72 4.65 0 2.32-1.72 4.24-4.12 4.24-2.95 0-5.25-2.27-5.25-5.55 0-2.78 1.67-4.6 3.22-6.28 1.18-1.3 2.33-2.52 2.48-4.42Z" {...iconStrokeProps} />
          <path d="M14.6 6.35c2.12 1.5 3.82 3.58 3.82 6.98 0 3.4-2.28 6.02-5.55 6.37" {...iconStrokeProps} />
        </>
      );
    case "auth":
      return (
        <>
          <path d="M12 3.4 5.4 6.7v5.1c0 3.82 2.68 6.6 6.6 7.65 3.92-1.05 6.6-3.83 6.6-7.65V6.7L12 3.4Z" {...iconStrokeProps} />
          <path d="m8.85 12.1 2.05 2.05 4.25-4.55" {...iconStrokeProps} />
        </>
      );
    case "identity":
      return (
        <>
          <path d="M5 6.15c0-.92.73-1.65 1.65-1.65h10.7c.92 0 1.65.73 1.65 1.65v11.7c0 .92-.73 1.65-1.65 1.65H6.65c-.92 0-1.65-.73-1.65-1.65V6.15Z" {...iconStrokeProps} />
          <path d="M8.2 15.6c.62-1.38 1.95-2.15 3.45-2.15s2.83.77 3.45 2.15M11.65 11.4a2.05 2.05 0 1 0 0-4.1 2.05 2.05 0 0 0 0 4.1Z" {...iconStrokeProps} />
          <path d="M16.35 8.2h.95M16.35 11h.95" {...iconStrokeProps} />
        </>
      );
    case "education":
      return (
        <>
          <path d="m4 8.2 8-4.1 8 4.1-8 4.1-8-4.1Z" {...iconStrokeProps} />
          <path d="M7 10.05v4.1c1.28 1.25 2.95 1.88 5 1.88s3.72-.63 5-1.88v-4.1" {...iconStrokeProps} />
          <path d="M20 8.2v5.35" {...iconStrokeProps} />
        </>
      );
    case "photo":
      return (
        <>
          <path d="M6.2 5.25h11.6c.95 0 1.7.75 1.7 1.7v10.1c0 .95-.75 1.7-1.7 1.7H6.2c-.95 0-1.7-.75-1.7-1.7V6.95c0-.95.75-1.7 1.7-1.7Z" {...iconStrokeProps} />
          <path d="M9.35 11.1a1.7 1.7 0 1 0 0-3.4 1.7 1.7 0 0 0 0 3.4Z" {...iconStrokeProps} />
          <path d="m5.2 16.9 3.1-3.08c.55-.55 1.42-.55 1.97 0l1.25 1.25 2.05-2.05c.55-.55 1.42-.55 1.97 0l3.25 3.25" {...iconStrokeProps} />
        </>
      );
    case "form":
      return (
        <>
          <path d="M6.4 3.8h8.1l3.1 3.1v11.75c0 .85-.7 1.55-1.55 1.55H6.4c-.85 0-1.55-.7-1.55-1.55V5.35c0-.85.7-1.55 1.55-1.55Z" {...iconStrokeProps} />
          <path d="M14.2 3.95V7.2h3.25M8.15 10.15h7.7M8.15 13.55h7.7M8.15 16.95h4.8" {...iconStrokeProps} />
        </>
      );
    case "file":
      return (
        <>
          <path d="M7 3.8h7.15l3.85 3.85v10.95c0 .9-.7 1.6-1.6 1.6H7c-.9 0-1.6-.7-1.6-1.6V5.4c0-.9.7-1.6 1.6-1.6Z" {...iconStrokeProps} />
          <path d="M13.9 4v4h4M8.6 12.2h6.8M8.6 15.6h4.7" {...iconStrokeProps} />
        </>
      );
    case "image":
      return (
        <>
          <path d="M5 6.1c0-.9.7-1.6 1.6-1.6h10.8c.9 0 1.6.7 1.6 1.6v11.8c0 .9-.7 1.6-1.6 1.6H6.6c-.9 0-1.6-.7-1.6-1.6V6.1Z" {...iconStrokeProps} />
          <path d="M8.8 10.25a1.45 1.45 0 1 0 0-2.9 1.45 1.45 0 0 0 0 2.9Z" {...iconStrokeProps} />
          <path d="m5.55 17.35 3.2-3.2c.5-.5 1.3-.5 1.8 0l1.18 1.18 2.25-2.25c.5-.5 1.3-.5 1.8 0l2.65 2.65" {...iconStrokeProps} />
        </>
      );
    case "date":
      return (
        <>
          <path d="M6.1 5.2h11.8c.9 0 1.6.7 1.6 1.6v11.1c0 .9-.7 1.6-1.6 1.6H6.1c-.9 0-1.6-.7-1.6-1.6V6.8c0-.9.7-1.6 1.6-1.6Z" {...iconStrokeProps} />
          <path d="M8.2 3.8v3M15.8 3.8v3M4.8 9.35h14.4M8.25 13.1h2M13.8 13.1h2M8.25 16.25h2" {...iconStrokeProps} />
        </>
      );
    default:
      return null;
  }
}

/** Render a learner-side icon through a stable semantic SVG API. */
function StudentIcon({ name, className = "" }: StudentIconProps) {
  return (
    <svg
      className={className}
      viewBox="0 0 24 24"
      aria-hidden="true"
      focusable="false"
      style={{ display: "block", width: "1em", height: "1em", flex: "0 0 auto" }}
    >
      {renderIconContent(name)}
    </svg>
  );
}

export default StudentIcon;
