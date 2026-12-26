import { defineConfig } from "vite";
const gateway = "http://127.0.0.1:" + (process.env.TRAEFIK_PORT || 8080);
export default defineConfig({
  server: {
    host: "127.0.0.1",
    strictPort: true,
    proxy: {
      "/live": { target: gateway, ws: true },
      "/identity/": gateway,
      "/trips": gateway,
      "/payments": gateway,
    },
  },
});
