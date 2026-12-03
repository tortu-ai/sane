/**
 * Landing page — acknowledges the scaffolded app prefix (FR-013/FR-019).
 * The data-sane-prefix marker is the stable hook for init's hello-world
 * smoke check; keep it if you rework this page.
 */
export default function Home() {
  return (
    <main
      data-sane-prefix="demo"
      className="flex min-h-screen flex-col items-center justify-center gap-6 p-8"
    >
      <h1 className="text-4xl font-bold tracking-tight">demo-app</h1>
      <p className="text-lg">
        <code className="rounded bg-black/10 px-2 py-1 font-mono">demo</code>{" "}
        is alive.
      </p>
      <div className="text-sm opacity-70">
        <p>dev: https://demo.localhost</p>
        <p>production: https://demo.example.com</p>
        <p>sane-core 1.0.0 · scaffolded by sane-cli 2.0.0</p>
      </div>
      <footer className="mt-8 text-xs opacity-50">A Sane Build.</footer>
    </main>
  );
}
