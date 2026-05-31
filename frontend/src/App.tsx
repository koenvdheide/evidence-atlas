import { BrowserRouter, Link, Navigate, Outlet, Route, Routes } from "react-router-dom";

import BoundaryNotice from "./components/BoundaryNotice";
import CompoundCard from "./pages/CompoundCard";
import CompoundIndex from "./pages/CompoundIndex";
import MethodologyPage from "./pages/MethodologyPage";
import SourcesPage from "./pages/SourcesPage";

function AtlasLayout() {
  return (
    <div className="atlas-shell">
      <header className="top-bar">
        <div className="content-wrap top-bar-inner">
          <Link className="brand" to="/compounds">
            Evidence Atlas
          </Link>
          <nav aria-label="Primary navigation">
            <Link to="/compounds">Compounds</Link>
            <Link to="/sources">Sources</Link>
            <Link to="/methodology">Methodology</Link>
          </nav>
        </div>
      </header>
      <BoundaryNotice />
      <main>
        <Outlet />
      </main>
    </div>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AtlasLayout />}>
          <Route index element={<Navigate replace to="/compounds" />} />
          <Route path="compounds" element={<CompoundIndex />} />
          <Route path="compounds/:compoundId" element={<CompoundCard />} />
          <Route path="sources" element={<SourcesPage />} />
          <Route path="methodology" element={<MethodologyPage />} />
          <Route path="*" element={<Navigate replace to="/compounds" />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
