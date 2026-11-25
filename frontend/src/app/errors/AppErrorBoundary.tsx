import { Component, type ErrorInfo, type ReactNode } from "react";
import { ErrorState } from "../../components/feedback/Feedback";
import styles from "./AppErrorBoundary.module.css";

type Props = { children: ReactNode };
type State = { failed: boolean };

export class AppErrorBoundary extends Component<Props, State> {
  state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("GRIID render error", error, info.componentStack);
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <div className={styles.fallback}>
        <ErrorState
          message="La interfaz encontró un error inesperado. Recarga para volver a intentarlo."
          onRetry={() => window.location.reload()}
        />
      </div>
    );
  }
}
