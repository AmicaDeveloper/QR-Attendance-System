import { Component } from "react";
import { Button, ErrorState } from "./ui";

export class ErrorBoundary extends Component {
  state = { error: null };
  static getDerivedStateFromError(error) { return { error }; }
  componentDidCatch(error, info) { console.error("UI error", error, info?.componentStack); }
  componentDidUpdate(prev) { if (this.state.error && prev.resetKey !== this.props.resetKey) this.setState({ error: null }); }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="card" style={{ margin: "2rem auto", maxWidth: 560 }}>
        <ErrorState title="Something went wrong on this page" error={{ message: "The page hit an unexpected problem. Your data is safe. You can try again or go back." }} />
        <div className="row" style={{ justifyContent: "center" }}>
          <Button onClick={() => this.setState({ error: null })}>Try again</Button>
          <Button variant="secondary" onClick={() => { window.location.assign("/"); }}>Go to start</Button>
        </div>
      </div>
    );
  }
}
