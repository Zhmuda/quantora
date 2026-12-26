import { viteSingleFile } from "vite-plugin-singlefile";
export default {
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  plugins: [viteSingleFile()],
};
