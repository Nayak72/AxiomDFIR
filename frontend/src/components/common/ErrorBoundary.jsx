import React from 'react';
import { useNavigate } from 'react-router-dom';

class ErrorBoundaryInner extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, message: '' };
  }

  static getDerivedStateFromError(err) {
    return { hasError: true, message: err?.message || 'Unexpected view error' };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="section-block" role="alert">
          <h2>Workspace view failed to render</h2>
          <p className="muted" style={{ marginTop: 6 }}>{this.state.message}</p>
          <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
            <button type="button" className="btn" onClick={() => this.setState({ hasError: false, message: '' })}>
              Retry view
            </button>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => {
                this.setState({ hasError: false, message: '' });
                this.props.onResetHome?.();
              }}
            >
              Return to Case Overview
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

export function ErrorBoundary({ children }) {
  const navigate = useNavigate();
  return <ErrorBoundaryInner onResetHome={() => navigate('/')}>{children}</ErrorBoundaryInner>;
}
