import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    strictPort: true,
    // shared/port_assets.json proje kökünde; geliştirme sunucusunun okuyabilmesi için
    fs: { allow: [".."] },
  },
  build: {
    rolldownOptions: {
      output: {
        // Büyük kütüphaneleri ayrı, önbelleğe alınabilir paketlere böl.
        // Uygulama kodu değiştiğinde tarayıcı bu paketleri yeniden indirmez.
        codeSplitting: {
          groups: [
            // Dünya haritası yalnızca Tehdit İstihbaratı sayfasında yüklenir
            { name: "vendor-map", test: /node_modules[\\/](world-atlas|topojson-client)[\\/]/, priority: 40 },
            { name: "vendor-react", test: /node_modules[\\/](react|react-dom|react-router|react-router-dom|scheduler)[\\/]/, priority: 30 },
            { name: "vendor-charts", test: /node_modules[\\/](recharts|d3-[^\\/]+|victory-vendor|es-toolkit|immer|reselect|@reduxjs|redux|react-redux|use-sync-external-store|decimal\.js-light|eventemitter3|tiny-invariant|clsx)[\\/]/, priority: 20 },
            { name: "vendor-motion", test: /node_modules[\\/](framer-motion|motion-dom|motion-utils)[\\/]/, priority: 20 },
            { name: "vendor", test: /node_modules[\\/]/, priority: 10 },
          ],
        },
      },
    },
  },
});
