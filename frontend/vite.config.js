import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, "..", "");
  const port = env.JOYFLOW_PORT || "8765";
  return {
    envDir: "..",
    server: {
      // Bind IPv4 explicitly: on Windows "localhost" often resolves to ::1,
      // which the backend probe (http://127.0.0.1:5173) cannot reach.
      host: "127.0.0.1",
      port: 5173,
      strictPort: true,
      proxy: {
        "/api": {
          target: `http://127.0.0.1:${port}`,
          changeOrigin: false,
        },
      },
    },
    build: {
      outDir: "dist",
      emptyOutDir: true,
      sourcemap: false,
      rollupOptions: {
        input: {
          main: "index.html",
        },
      },
    },
  };
});
