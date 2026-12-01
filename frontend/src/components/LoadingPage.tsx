export function LoadingPage() {
  return (
    <main className="loading-page" role="status" aria-live="polite" aria-busy="true">
      <span className="loading-page__mark" aria-hidden="true">
        <svg viewBox="0 0 32 32">
          <path d="M4 8h14v15H4zM18 13h6l4 5v5H18z" />
          <circle cx="9" cy="24" r="2" />
          <circle cx="23" cy="24" r="2" />
        </svg>
      </span>
      <span className="loading-page__spinner" aria-hidden="true" />
      <p className="loading-page__label">Loading your OptiFreight workspace…</p>
    </main>
  );
}
