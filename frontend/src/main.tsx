import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { createBrowserRouter, Link, Route, Routes } from "react-router";
import { RouterProvider } from "react-router/dom";
import { api, ApiError, type Session } from "./api";
import { Shell } from "./components/Shell";
import { LoadState, PageHead } from "./components/ui";
import "./index.css";
import "./lamp";
import { Audit } from "./pages/Audit";
import { DocumentPage } from "./pages/DocumentPage";
import { Documents } from "./pages/Documents";
import { Incidents } from "./pages/Incidents";
import { Login } from "./pages/Login";
import { OverviewPage } from "./pages/Overview";
import { TestDestinations } from "./pages/TestDestinations";
import { Validation } from "./pages/Validation";

const client = new QueryClient({
  defaultOptions: { queries: { retry: false, staleTime: 5_000 } },
});
client.getQueryCache().subscribe((event) => {
  const error = event.query.state.error;
  if (event.type === "updated" && error instanceof ApiError && error.status === 401) client.setQueryData<Session>(["session"], (s) => ({ demo: s?.demo ?? false, user: null }));
});

function App() {
  const session = useQuery({ queryKey: ["session"], queryFn: () => api<Session>("/auth/session"), staleTime: Infinity });
  if (!session.data) return <div className="p-8"><LoadState query={session} /></div>;
  const { user, demo } = session.data;
  if (!user) return <Login demo={demo} />;
  return (
    <Routes>
      <Route element={<Shell user={user} />}>
        <Route index element={<OverviewPage user={user} demo={demo} />} />
        <Route path="documents" element={<Documents user={user} />} />
        <Route path="documents/:id" element={<DocumentPage />} />
        <Route path="test" element={<TestDestinations user={user} />} />
        <Route path="incidents/:id?" element={<Incidents user={user} />} />
        <Route path="audit" element={<Audit />} />
        <Route path="validation" element={<Validation user={user} />} />
        <Route path="*" element={<PageHead title="This page doesn't exist"><Link className="link" to="/">Go to the overview</Link></PageHead>} />
      </Route>
    </Routes>
  );
}

const router = createBrowserRouter([{ path: "*", Component: App }]);

createRoot(document.getElementById("root")!).render(
  <StrictMode><QueryClientProvider client={client}><RouterProvider router={router} /></QueryClientProvider></StrictMode>,
);
