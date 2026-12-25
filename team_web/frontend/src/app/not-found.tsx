import Link from "next/link";

export default function NotFound() {
  return (
    <div
      className="p-8 rounded-2xl border bg-[var(--bg-card)] text-center space-y-3"
      style={{
        borderColor: "var(--border)",
        boxShadow: "var(--shadow-card)",
      }}
    >
      <h1 className="text-2xl font-bold text-[var(--text-primary)]">
        Page Not Found
      </h1>
      <p className="text-sm text-[var(--text-secondary)]">
        The requested Control Plane route does not exist.
      </p>
      <Link
        href="/"
        prefetch={false}
        className="inline-block px-4 py-2 rounded-xl text-xs font-semibold"
        style={{
          backgroundColor: "var(--lavender-deep)",
          color: "#ffffff",
        }}
      >
        Back to Overview
      </Link>
    </div>
  );
}
