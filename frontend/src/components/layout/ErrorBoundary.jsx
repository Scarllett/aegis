import { Component } from "react";
import { ErrorState } from "../ui/States";

/** Bir sayfa çökerse tüm uygulama yerine yalnızca o alan hata gösterir. */
export default class ErrorBoundary extends Component {
  state = { error: null };

  static getDerivedStateFromError(error) {
    return { error };
  }

  componentDidCatch(error, info) {
    console.error("AEGIS arayüz hatası:", error, info.componentStack);
  }

  render() {
    if (this.state.error) {
      return (
        <ErrorState
          title="Bu bölüm görüntülenirken bir hata oluştu"
          detail={this.state.error.message}
          onRetry={() => this.setState({ error: null })}
        />
      );
    }
    return this.props.children;
  }
}
