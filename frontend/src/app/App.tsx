// Маршруты разделов. Провайдеры функциональных контекстов — на уровне страниц.
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { BayesPage } from "../features/bayes/BayesPage";
import { MeasuresPage } from "../features/measures/MeasuresPage";
import { DataPage } from "../features/network/DataPage";
import { NetworkPage } from "../features/network/NetworkPage";
import { ParametersPage } from "../features/parameters/ParametersPage";
import { ReliabilityPage } from "../features/reliability/ReliabilityPage";
import { SimulationPage } from "../features/simulation/SimulationPage";
import { Layout } from "./Layout";
import { ProjectProvider } from "./ProjectContext";

export function App() {
  return (
    <BrowserRouter>
      <ProjectProvider>
        <Layout>
          <Routes>
            <Route path="/" element={<Navigate to="/network" replace />} />
            <Route path="/network" element={<NetworkPage />} />
            <Route path="/data" element={<DataPage />} />
            <Route path="/parameters" element={<ParametersPage />} />
            <Route path="/simulation" element={<SimulationPage />} />
            <Route path="/reliability" element={<ReliabilityPage />} />
            <Route path="/bayes" element={<BayesPage />} />
            <Route path="/measures" element={<MeasuresPage />} />
            <Route path="*" element={<Navigate to="/network" replace />} />
          </Routes>
        </Layout>
      </ProjectProvider>
    </BrowserRouter>
  );
}
