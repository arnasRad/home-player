import tailwindcss from "@tailwindcss/vite";
import { defineConfig } from "vite";

// Qt 6.12 WebEngine ships a Chromium 130+ engine, so modern CSS and JS work as-is.
export default defineConfig({ plugins: [tailwindcss()], build: { target: "chrome130" } });
