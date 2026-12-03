import { Suspense, useState } from "react";
import { Outlet } from "react-router-dom";
import Sidebar from "./Sidebar";
import Topbar from "./Topbar";
import CriticalBanner from "./CriticalBanner";
import ConnectionNotice from "./ConnectionNotice";
import Toaster from "./Toaster";
import AlertDrawer from "../alerts/AlertDrawer";
import ErrorBoundary from "./ErrorBoundary";
import { Skeleton } from "../ui/States";

function PageFallback() {
  return (
    <div className="space-y-3">
      <Skeleton className="h-24" />
      <Skeleton className="h-72" />
    </div>
  );
}

export default function AppLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="flex h-full">
      <Sidebar
        collapsed={collapsed}
        onToggle={() => setCollapsed((c) => !c)}
        mobileOpen={mobileOpen}
        onMobileClose={() => setMobileOpen(false)}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar onMenu={() => setMobileOpen(true)} />
        <ConnectionNotice />
        <CriticalBanner />
        <main className="min-h-0 flex-1 overflow-y-auto p-3 sm:p-4">
          <ErrorBoundary>
            <Suspense fallback={<PageFallback />}>
              <Outlet />
            </Suspense>
          </ErrorBoundary>
        </main>
      </div>
      <AlertDrawer />
      <Toaster />
    </div>
  );
}
