import { Navigate, Route, Routes, useParams } from "react-router-dom";
import { RequireAdmin } from "./auth/RequireAdmin";
import { RequireAuth } from "./auth/RequireAuth";
import { AppShell } from "./components/layout/AppShell";
import { ReauthDialog } from "./components/ReauthDialog";
import { Archive } from "./pages/Archive";
import { Audit } from "./pages/Audit";
import { Dashboard } from "./pages/Dashboard";
import { Home } from "./pages/Home";
import { PrivacyPolicy, Terms } from "./pages/Legal";
import { MyTasks } from "./pages/MyTasks";
import { NewProject } from "./pages/NewProject";
import { NotAuthorized } from "./pages/NotAuthorized";
import { NotFound } from "./pages/NotFound";
import { PersonDetail } from "./pages/PersonDetail";
import { ProjectDetail } from "./pages/ProjectDetail";
import { Projects } from "./pages/Projects";
import { TaskDetail } from "./pages/TaskDetail";
import { Templates } from "./pages/Templates";
import { Users } from "./pages/Users";
import { Assignments } from "./pages/Assignments";

/** Old links to a person's work page moved from /users/:id to /assignments/:id. */
function OldPersonLink() {
  const { id = "" } = useParams();
  return <Navigate to={`/assignments/${id}`} replace />;
}

export function App() {
  return (
    <>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/not-authorized" element={<NotAuthorized />} />
        <Route path="/privacy" element={<PrivacyPolicy />} />
        <Route path="/terms" element={<Terms />} />

        <Route element={<RequireAuth />}>
          <Route element={<AppShell />}>
            <Route path="/my-tasks" element={<MyTasks />} />
            <Route path="/projects" element={<Projects />} />
            <Route path="/tasks/:id" element={<TaskDetail />} />

            <Route element={<RequireAdmin />}>
              <Route path="/dashboard" element={<Dashboard />} />
              <Route path="/projects/new" element={<NewProject />} />
              <Route path="/templates" element={<Templates />} />
              <Route path="/users" element={<Users />} />
              <Route path="/users/:id" element={<OldPersonLink />} />
              <Route path="/assignments" element={<Assignments />} />
              <Route path="/assignments/:id" element={<PersonDetail />} />
              <Route path="/archive" element={<Archive />} />
              <Route path="/audit" element={<Audit />} />
            </Route>

            <Route path="/projects/:id" element={<ProjectDetail />} />
          </Route>
        </Route>

        <Route path="*" element={<NotFound />} />
      </Routes>
      <ReauthDialog />
    </>
  );
}
