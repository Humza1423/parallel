import { defineConfig } from "vite";
import { cpSync, createReadStream } from "node:fs";
import { resolve } from "node:path";

const backend = "http://127.0.0.1:7390";
export default defineConfig({
  build: { assetsDir: "static" },
  server: {
    port: 5179,
    strictPort: true,
    proxy: {
      "/api": {
        target: backend,
        changeOrigin: true,
        configure(proxy) {
          proxy.on("proxyReq", (outbound, req) => {
            if (
              req.headers.origin &&
              req.headers.origin === "http://" + req.headers.host
            )
              outbound.setHeader("origin", backend);
          });
        },
      },
    },
  },
  plugins: [
    {
      name: "bundled-type-and-portraits",
      configureServer(server) {
        server.middlewares.use((req, _res, next) => {
          if (
            req.url &&
            /^\/assets\/(fonts|portraits)\/[a-z-]+\.(jpg|woff2)$/.test(req.url)
          ) {
            _res.setHeader(
              "Content-Type",
              req.url.endsWith(".jpg") ? "image/jpeg" : "font/woff2",
            );
            createReadStream(resolve("../ui", req.url.slice(8)))
              .on("error", next)
              .pipe(_res);
            return;
          }
          next();
        });
      },
      writeBundle() {
        for (const folder of ["fonts", "portraits"])
          cpSync(resolve("../ui", folder), resolve("dist/assets", folder), {
            recursive: true,
          });
      },
    },
  ],
});
