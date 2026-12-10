import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import axios from 'axios';
import { fetchCases, fetchScenarios, fetchWorkspace } from '../services/api.js';

const InvestigationContext = createContext(null);

export const useInvestigation = () => useContext(InvestigationContext);

export function InvestigationProvider({ children }) {
  const [cases, setCases] = useState([]);
  const [scenarios, setScenarios] = useState([]);
  const [id, setIdState] = useState(() => localStorage.getItem('axiom-case') || '');
  const [workspace, setWorkspace] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [mutating, setMutating] = useState(false);
  const [rev, setRev] = useState(0);
  const [connection, setConnection] = useState('checking');
  const [toast, setToast] = useState('');
  const [inspector, setInspector] = useState(null);
  const [modal, setModal] = useState(null);
  const [reportSnapshot, setReportSnapshotState] = useState(null);

  const generation = useRef(0);
  const activeIdRef = useRef(id);
  const snapshotRef = useRef(null);

  const setReportSnapshot = useCallback((next) => {
    const prev = snapshotRef.current;
    if (prev?.objectUrl && prev.objectUrl !== next?.objectUrl) {
      URL.revokeObjectURL(prev.objectUrl);
    }
    snapshotRef.current = next;
    setReportSnapshotState(next);
  }, []);

  useEffect(() => {
    return () => {
      if (snapshotRef.current?.objectUrl) {
        URL.revokeObjectURL(snapshotRef.current.objectUrl);
      }
    };
  }, []);

  const refresh = useCallback(() => setRev((x) => x + 1), []);

  const setId = useCallback(
    (nextId) => {
      activeIdRef.current = nextId;
      localStorage.setItem('axiom-case', nextId || '');
      setModal(null);
      setInspector(null);
      setReportSnapshot(null);
      setWorkspace(null);
      setError('');
      setIdState(nextId);
    },
    [setReportSnapshot]
  );

  useEffect(() => {
    const controller = new AbortController();
    fetchScenarios(controller.signal)
      .then((r) => setScenarios(r.data))
      .catch(() => {});
    return () => controller.abort();
  }, [rev]);

  useEffect(() => {
    const controller = new AbortController();
    setConnection('checking');
    fetchCases(controller.signal)
      .then((r) => {
        setCases(r.data);
        setConnection('reachable');
      })
      .catch((e) => {
        if (!axios.isCancel(e)) {
          setConnection('unavailable');
          setError(e.message);
        }
      });
    return () => controller.abort();
  }, [rev]);

  useEffect(() => {
    localStorage.setItem('axiom-case', id || '');
    const reqGen = ++generation.current;
    const requestedId = id;
    if (!requestedId) {
      setWorkspace(null);
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    fetchWorkspace(requestedId, controller.signal)
      .then((r) => {
        if (reqGen === generation.current && activeIdRef.current === requestedId) {
          setWorkspace(r.data);
          setError('');
        }
      })
      .catch((e) => {
        if (axios.isCancel(e)) return;
        if (reqGen === generation.current && activeIdRef.current === requestedId) {
          if (e.response?.status === 409) {
            setError('Workspace snapshot changed concurrently during assembly. Click Retry to reload a consistent snapshot.');
          } else {
            setError(e.response?.data?.detail?.message || e.response?.data?.detail || e.message);
          }
          if (e.response?.status === 404) {
            setId('');
          }
        }
      })
      .finally(() => {
        if (reqGen === generation.current) {
          setLoading(false);
        }
      });
    return () => {
      controller.abort();
      generation.current += 1;
    };
  }, [id, rev, setId]);

  const act = useCallback(
    async (fn, successMsg = 'Action completed.') => {
      if (mutating) return null;
      const startedCaseId = activeIdRef.current;
      try {
        setMutating(true);
        setError('');
        setToast('');
        const res = await fn();
        if (activeIdRef.current === startedCaseId) {
          if (successMsg) setToast(successMsg);
          refresh();
        } else {
          // Case changed while mutation was in flight; refresh list cleanly without overwriting new case messages
          refresh();
        }
        return res;
      } catch (e) {
        if (activeIdRef.current === startedCaseId) {
          setError(e.response?.data?.detail?.message || e.message);
        }
        return null;
      } finally {
        setMutating(false);
      }
    },
    [mutating, refresh]
  );

  const openInspector = useCallback((type, data) => {
    setInspector({ type, data });
  }, []);

  const closeInspector = useCallback(() => {
    setInspector(null);
  }, []);

  const openEvidenceById = useCallback(
    (evidenceId) => {
      const item = workspace?.evidence?.find((e) => e.id === evidenceId);
      if (item) {
        setInspector({ type: 'evidence', data: item });
      }
    },
    [workspace]
  );

  const openCreateCase = useCallback(() => setModal({ type: 'create_case' }), []);
  const openRegisterModal = useCallback(
    (sourceType = 'network') => setModal({ type: 'register_evidence', payload: { sourceType } }),
    []
  );
  const openRecoverModal = useCallback(
    (evidenceItem) => setModal({ type: 'recover_evidence', payload: evidenceItem }),
    []
  );
  const openLabTools = useCallback(() => setModal({ type: 'lab_tools' }), []);
  const closeModal = useCallback(() => setModal(null), []);

  return (
    <InvestigationContext.Provider
      value={{
        cases,
        scenarios,
        id,
        setId,
        workspace,
        error,
        setError,
        loading,
        mutating,
        refresh,
        act,
        connection,
        toast,
        setToast,
        inspector,
        openInspector,
        closeInspector,
        openEvidenceById,
        modal,
        openCreateCase,
        openRegisterModal,
        openRecoverModal,
        openLabTools,
        closeModal,
        reportSnapshot,
        setReportSnapshot,
      }}
    >
      {children}
    </InvestigationContext.Provider>
  );
}
