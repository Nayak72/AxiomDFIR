import React from 'react';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { InvestigationProvider } from './context/InvestigationContext.jsx';
import { WorkbenchLayout } from './layouts/WorkbenchLayout.jsx';
import CaseOverview from './pages/CaseOverview.jsx';
import EvidenceVault from './pages/EvidenceVault.jsx';
import IncidentExplorer from './pages/IncidentExplorer.jsx';
import InvestigationEngine from './pages/InvestigationEngine.jsx';
import ResponseReport from './pages/ResponseReport.jsx';
import ResearchLab from './pages/ResearchLab.jsx';

export default function App() {
  return (
    <BrowserRouter>
      <InvestigationProvider>
        <WorkbenchLayout>
          <Routes>
            <Route path="/" element={<CaseOverview />} />
            <Route path="/evidence" element={<EvidenceVault />} />
            <Route path="/timeline" element={<IncidentExplorer />} />
            <Route path="/investigation" element={<InvestigationEngine />} />
            <Route path="/response" element={<ResponseReport />} />
            <Route path="/research" element={<ResearchLab />} />
          </Routes>
        </WorkbenchLayout>
      </InvestigationProvider>
    </BrowserRouter>
  );
}
