"use client";

import { useEffect, useState } from "react";
import { Alert, Spin } from "antd";
import { ScenarioWorkspace } from "@/components/ScenarioWorkspace";
import {
  fetchHealth,
  fetchScenarios,
  type Health,
  type Scenario,
} from "@/lib/api";

export default function Home() {
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([fetchScenarios(), fetchHealth()])
      .then(([catalog, status]) => {
        setScenarios(catalog);
        setHealth(status);
      })
      .catch((reason: Error) => setError(reason.message));
  }, []);

  if (error) {
    return (
      <main style={{ padding: 32 }}>
        <Alert
          type="error"
          showIcon
          title="Backend unreachable"
          description={`${error}. Start the backend on port 8002 and reload.`}
        />
      </main>
    );
  }

  if (!scenarios.length) {
    return (
      <main style={{ padding: 32 }}>
        <Spin tip="Loading scenario catalog">
          <div style={{ height: 120 }} />
        </Spin>
      </main>
    );
  }

  return (
    <main style={{ padding: 32, maxWidth: 1400, margin: "0 auto" }}>
      <ScenarioWorkspace scenarios={scenarios} health={health} />
    </main>
  );
}
