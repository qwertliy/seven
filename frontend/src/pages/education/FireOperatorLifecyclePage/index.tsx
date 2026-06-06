import FireOperatorLifecyclePanel from "./panel";
import type { LifecycleFlowType, LifecycleNode } from "@/api/educationLifecycle";

/** Render the fire operator lifecycle tab content. */
function FireOperatorLifecyclePage(props: {
  workTypeId?: number;
  workTypeName?: string;
  flowType?: LifecycleFlowType;
  nodes?: Array<{ node: LifecycleNode; nodeName: string }>;
}) {
  return <FireOperatorLifecyclePanel {...props} />;
}

export default FireOperatorLifecyclePage;
