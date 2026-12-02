import { Component, type ErrorInfo, type ReactNode } from "react";

interface ErrorBoundaryProps {
  children: ReactNode;
  resetKey?: string | number;
}

interface ErrorBoundaryState {
  hasError: boolean;
  message?: string;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      message: error?.message || "Đã xảy ra lỗi hiển thị không mong muốn.",
    };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("UI ErrorBoundary caught error:", error, info.componentStack);
  }

  componentDidUpdate(prevProps: ErrorBoundaryProps): void {
    if (this.state.hasError && prevProps.resetKey !== this.props.resetKey) {
      this.setState({ hasError: false, message: undefined });
    }
  }

  render(): ReactNode {
    if (this.state.hasError) {
      return (
        <section className="panel" role="alert">
          <h2>Đã xảy ra lỗi hiển thị</h2>
          <p className="status-pill status-danger">
            {this.state.message ?? "Không thể hiển thị nội dung màn hình này."}
          </p>
          <div className="form-actions">
            <button
              className="primary-button"
              onClick={() => this.setState({ hasError: false, message: undefined })}
              type="button"
            >
              Thử hiển thị lại
            </button>
            <button
              className="secondary-button"
              onClick={() => window.location.reload()}
              type="button"
            >
              Tải lại trang
            </button>
          </div>
        </section>
      );
    }
    return this.props.children;
  }
}
