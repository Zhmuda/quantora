import { viteSingleFile } from "vite-plugin-singlefile";
export default {
  server: {
    proxy: {
      "/api": {
        target: process.env.API_TARGET || "http://127.0.0.1:8000",
        changeOrigin: false, // Preserve the local Host accepted by FastAPI.
      },
    },
  },
  plugins: [viteSingleFile()],
};
