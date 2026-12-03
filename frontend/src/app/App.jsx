import { lazy } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { MotionConfig } from "framer-motion";
import { AegisProvider } from "../store/AegisProvider";
import AppLayout from "../components/layout/AppLayout";
import Overview from "../pages/Overview";
import { EmptyState } from "../components/ui/States";

// Ağır sayfalar (harita, grafikler) ihtiyaç olunca yüklenir
const Events = lazy(() => import("../pages/Events"));
const Assets = lazy(() => import("../pages/Assets"));
const Intel = lazy(() => import("../pages/Intel"));
const ModelPerformance = lazy(() => import("../pages/ModelPerformance"));
const SystemStatus = lazy(() => import("../pages/SystemStatus"));

export default function App() {
  return (
    <MotionConfig reducedMotion="user">
      <AegisProvider>
        <BrowserRouter>
            <Routes>
              <Route element={<AppLayout />}>
                <Route index element={<Overview />} />
                <Route path="olaylar" element={<Events />} />
                <Route path="varliklar" element={<Assets />} />
                <Route path="istihbarat" element={<Intel />} />
                <Route path="model" element={<ModelPerformance />} />
                <Route path="sistem" element={<SystemStatus />} />
                <Route path="*" element={<EmptyState title="Sayfa bulunamadı" hint="Soldaki menüden bir sayfa seçin." />} />
              </Route>
            </Routes>
        </BrowserRouter>
      </AegisProvider>
    </MotionConfig>
  );
}
