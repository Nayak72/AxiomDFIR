import axios from 'axios';

export const API_BASE = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api';

export const api = axios.create({
  baseURL: API_BASE,
});

export const fetchCases = (signal) => api.get('/cases', { signal });
export const fetchWorkspace = (caseId, signal) => api.get(`/cases/${caseId}/workspace`, { signal });
export const fetchScenarios = (signal) => api.get('/demo/scenarios', { signal });
export const fetchResearchVariations = (signal) => api.get('/research/variations', { signal });
export const fetchGraph = (caseId, includeBackground, signal) =>
  api.get(`/cases/${caseId}/graph`, { params: { include_background: includeBackground }, signal });
export const fetchEvidenceDetails = (evidenceId, signal) =>
  Promise.all([
    api.get(`/evidence/${evidenceId}/events`, { signal }),
    api.get(`/evidence/${evidenceId}/custody`, { signal }),
  ]);
