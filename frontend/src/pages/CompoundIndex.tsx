import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { fetchCompounds } from "../api";
import Badge from "../components/Badge";
import { safetyStateLabel, statusLabel } from "../labels";
import type { ClinicalProgram, CompoundSummary } from "../types";

type LoadState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; rows: CompoundSummary[] };

function programLabel(program: string | ClinicalProgram): string {
  return typeof program === "string" ? program : program.name;
}

function joinOrEmpty(values: string[], emptyLabel: string): string {
  return values.length > 0 ? values.join(", ") : emptyLabel;
}

export default function CompoundIndex() {
  const [state, setState] = useState<LoadState>({ status: "loading" });

  useEffect(() => {
    let isCurrent = true;

    setState({ status: "loading" });
    fetchCompounds()
      .then((rows) => {
        if (isCurrent) {
          setState({ status: "ready", rows });
        }
      })
      .catch((error: unknown) => {
        if (isCurrent) {
          setState({
            status: "error",
            message: error instanceof Error ? error.message : "Failed to fetch compounds"
          });
        }
      });

    return () => {
      isCurrent = false;
    };
  }, []);

  const rows = useMemo(() => {
    if (state.status !== "ready") {
      return [];
    }
    return [...state.rows].sort((left, right) => left.name.localeCompare(right.name));
  }, [state]);

  if (state.status === "loading") {
    return (
      <section className="content-wrap page-section">
        <h1>Compounds</h1>
        <p className="muted">Loading live atlas records...</p>
      </section>
    );
  }

  if (state.status === "error") {
    return (
      <section className="content-wrap page-section">
        <h1>Compounds</h1>
        <p className="error-text">{state.message}</p>
      </section>
    );
  }

  return (
    <section className="content-wrap page-section" aria-labelledby="compounds-title">
      <div className="section-heading">
        <div>
          <h1 id="compounds-title">Compounds</h1>
          <p className="lede">
            Live API rows from the promoted atlas snapshot. Source records remain separated from
            curated claims.
          </p>
        </div>
        <span className="record-count">{rows.length} records</span>
      </div>

      {rows.length === 0 ? (
        <p className="empty-state">No compound rows are available from the live API.</p>
      ) : (
        <div className="table-frame">
          <table>
            <caption className="sr-only">Compounds</caption>
            <thead>
              <tr>
                <th scope="col">Compound</th>
                <th scope="col">Aliases</th>
                <th scope="col">Primary targets</th>
                <th scope="col">Clinical programs</th>
                <th scope="col">Status</th>
                <th scope="col">Safety</th>
                <th scope="col">Snapshot</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => {
                const programs = row.clinical_programs.map(programLabel);
                return (
                  <tr key={row.id}>
                    <th scope="row">
                      <Link to={`/compounds/${row.id}`}>{row.name}</Link>
                    </th>
                    <td>{joinOrEmpty(row.aliases, "No aliases")}</td>
                    <td>{joinOrEmpty(row.primary_targets, "No target records")}</td>
                    <td>{joinOrEmpty(programs, "No bundled program records")}</td>
                    <td>
                      <span className="badge-list">
                        {row.clinical_status_badges.length > 0 ? (
                          row.clinical_status_badges.map((status) => (
                            <Badge key={status} tone="status" rawValue={status}>
                              {statusLabel(status)}
                            </Badge>
                          ))
                        ) : (
                          <span className="muted">No status</span>
                        )}
                      </span>
                    </td>
                    <td>
                      <Badge tone="safety" rawValue={row.safety_summary}>
                        {safetyStateLabel(row.safety_summary)}
                      </Badge>
                    </td>
                    <td>{row.latest_snapshot_timestamp ?? "No snapshot"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
