import type { PropsWithChildren } from "react";
import "./index.css";

/** Mount the cross-end Taro application shell. */
function App({ children }: PropsWithChildren) {
  return children;
}

export default App;
