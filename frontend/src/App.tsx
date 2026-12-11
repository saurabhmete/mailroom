import { Route, Routes } from "react-router-dom";

import { RequireAuth } from "./auth";
import { Shell } from "./components/Shell";
import { Add } from "./pages/Add";
import { Admin } from "./pages/Admin";
import { Alerts } from "./pages/Alerts";
import { Costs } from "./pages/Costs";
import { Due } from "./pages/Due";
import { ChangePassword } from "./pages/ChangePassword";
import { Inbox } from "./pages/Inbox";
import { Letter } from "./pages/Letter";
import { Login } from "./pages/Login";
import { Placeholder } from "./pages/Placeholder";
import { Settings } from "./pages/Settings";

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<RequireAuth />}>
        <Route path="/change-password" element={<ChangePassword />} />
        <Route element={<Shell />}>
          <Route index element={<Inbox />} />
          <Route path="add" element={<Add />} />
          <Route path="documents/:id" element={<Letter />} />
          <Route path="due" element={<Due />} />
          <Route path="costs" element={<Costs />} />
          <Route path="alerts" element={<Alerts />} />
          <Route path="settings" element={<Settings />} />
          <Route path="admin" element={<Admin />} />
          <Route path="*" element={<Placeholder title="Not found" step="-" />} />
        </Route>
      </Route>
    </Routes>
  );
}
