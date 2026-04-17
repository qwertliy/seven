import AuthBootstrap from "./components/auth/AuthBootstrap";
import AppRouter from "./router";

function App() {
  return (
    <AuthBootstrap>
      <AppRouter />
    </AuthBootstrap>
  );
}

export default App;
