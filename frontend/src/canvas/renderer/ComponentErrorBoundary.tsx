import { Component, type ErrorInfo, type ReactNode } from "react";
import { AlertTriangle } from "lucide-react";

interface Props {
  componentId: string;
  componentType: string;
  children: ReactNode;
  onError?: (componentId: string, error: Error) => void;
}

interface State {
  hasError: boolean;
  message: string;
}

export class ComponentErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message || "Rendering failed." };
  }

  componentDidCatch(error: Error, _info: ErrorInfo) {
    this.props.onError?.(this.props.componentId, error);
  }

  componentDidUpdate(prevProps: Props) {
    if (prevProps.children !== this.props.children && this.state.hasError) {
      this.setState({ hasError: false, message: "" });
    }
  }

  render() {
    if (this.state.hasError) {
      return (
        <div
          data-component-id={this.props.componentId}
          className="rounded-xl border border-[#ffd8db] bg-[#ffd8db]/40 p-3 text-xs text-[#a22f39]"
          role="alert"
        >
          <div className="flex items-center gap-1.5 font-extrabold">
            <AlertTriangle className="h-3.5 w-3.5" />
            <span>
              Error in {this.props.componentType} (#{this.props.componentId})
            </span>
          </div>
          <p className="mt-1 font-semibold">{this.state.message}</p>
        </div>
      );
    }
    return this.props.children;
  }
}
