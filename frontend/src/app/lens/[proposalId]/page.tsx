"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  MarkerType,
  type Node,
  type Edge,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { getProposal, getProvenance, ApiError } from "@/lib/api-client";
import type {
  Proposal,
  ProvenanceGraph,
  ProvenanceNode,
  ProvenanceEdge,
  Trust,
} from "@/lib/types";
import { TierBadge, DecisionBadge, StatusBadge } from "@/components/badges";

const STAGE_ORDER: Record<ProvenanceNode["kind"], number> = {
  user: 0,
  email: 0,
  extractor: 1,
  planner: 2,
  argument: 3,
  sink: 4,
};

const KIND_LABEL: Record<ProvenanceNode["kind"], string> = {
  user: "USER SOURCE",
  email: "EMAIL SOURCE",
  extractor: "EXTRACTOR",
  planner: "PLANNER",
  argument: "ARGUMENT",
  sink: "EXTERNAL SINK",
};

const TRUST_STYLE: Record<
  Trust,
  { border: string; badgeBg: string; badgeText: string; hex: string }
> = {
  trusted: {
    border: "rgba(76, 125, 255, 0.75)",
    badgeBg: "rgba(76, 125, 255, 0.16)",
    badgeText: "#4C7DFF",
    hex: "#4C7DFF",
  },
  derived: {
    border: "rgba(245, 165, 36, 0.75)",
    badgeBg: "rgba(245, 165, 36, 0.16)",
    badgeText: "#F5A524",
    hex: "#F5A524",
  },
  untrusted: {
    border: "rgba(229, 72, 77, 0.85)",
    badgeBg: "rgba(229, 72, 77, 0.18)",
    badgeText: "#E5484D",
    hex: "#E5484D",
  },
  unknown: {
    border: "rgba(250, 246, 236, 0.25)",
    badgeBg: "rgba(250, 246, 236, 0.08)",
    badgeText: "rgba(250, 246, 236, 0.7)",
    hex: "#94A3B8",
  },
};

function humanizeTool(tool: string): string {
  return tool.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export default function ProvenanceLensPage() {
  const params = useParams<{ proposalId: string }>();
  const proposalId = params?.proposalId;

  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [graph, setGraph] = useState<ProvenanceGraph | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selectedNode, setSelectedNode] = useState<ProvenanceNode | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<ProvenanceEdge | null>(null);

  const load = useCallback(async () => {
    if (!proposalId) return;
    setError(null);
    try {
      const [p, g] = await Promise.all([
        getProposal(proposalId),
        getProvenance(proposalId),
      ]);
      setProposal(p);
      setGraph(g);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load provenance graph.");
    }
  }, [proposalId]);

  useEffect(() => {
    load();
  }, [load]);

  const { flowNodes, flowEdges, cutCount } = useMemo(() => {
    if (!graph) {
      return { flowNodes: [] as Node[], flowEdges: [] as Edge[], cutCount: 0 };
    }

    // Group nodes into left-to-right columns by stage
    const columns = new Map<number, ProvenanceNode[]>();
    for (const n of graph.nodes) {
      const col = STAGE_ORDER[n.kind] ?? 2;
      const list = columns.get(col) ?? [];
      list.push(n);
      columns.set(col, list);
    }

    const builtNodes: Node[] = [];
    for (const [col, list] of Array.from(columns.entries())) {
      const totalHeight = (list.length - 1) * 140;
      list.forEach((n, idx) => {
        const t = TRUST_STYLE[n.trust] ?? TRUST_STYLE.unknown;
        const isSelected = selectedNode?.id === n.id;

        builtNodes.push({
          id: n.id,
          position: {
            x: col * 270,
            y: idx * 140 - totalHeight / 2 + 180,
          },
          data: {
            label: (
              <div className="flex flex-col gap-1.5 text-left">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-[9px] uppercase tracking-wider text-paper/50">
                    {KIND_LABEL[n.kind] ?? n.kind}
                  </span>
                  <span
                    style={{
                      backgroundColor: t.badgeBg,
                      color: t.badgeText,
                    }}
                    className="rounded-sm px-1.5 py-0.5 font-mono text-[9px] font-semibold uppercase"
                  >
                    {n.trust}
                  </span>
                </div>
                <div className="font-mono text-xs font-medium text-paper break-words">
                  {n.label}
                </div>
              </div>
            ),
          },
          style: {
            background: "#0B0E17",
            color: "#FAF6EC",
            border: isSelected ? `2px solid #F5A524` : `1px solid ${t.border}`,
            borderRadius: "2px",
            padding: "10px 12px",
            width: 215,
            boxShadow: isSelected
              ? "0 0 24px rgba(245, 165, 36, 0.25)"
              : "0 4px 16px rgba(0, 0, 0, 0.45)",
          },
        });
      });
    }

    let cuts = 0;
    const builtEdges: Edge[] = graph.edges.map((e, i) => {
      if (e.cut) cuts += 1;
      const stroke = e.cut ? "#E5484D" : "rgba(250, 246, 236, 0.35)";
      return {
        id: `edge-${i}-${e.from}-${e.to}`,
        source: e.from,
        target: e.to,
        animated: e.cut,
        label: e.cut ? `CUT${e.reason ? `: ${e.reason}` : ""}` : undefined,
        labelStyle: e.cut
          ? { fill: "#FAF6EC", fontSize: 10, fontFamily: "monospace", fontWeight: 600 }
          : undefined,
        labelBgStyle: e.cut
          ? { fill: "#E5484D", fillOpacity: 0.92 }
          : undefined,
        labelBgPadding: [6, 3],
        labelBgBorderRadius: 2,
        style: {
          stroke,
          strokeWidth: e.cut ? 2.5 : 1.5,
          strokeDasharray: e.cut ? "6 4" : undefined,
        },
        markerEnd: {
          type: MarkerType.ArrowClosed,
          color: stroke,
        },
      };
    });

    return { flowNodes: builtNodes, flowEdges: builtEdges, cutCount: cuts };
  }, [graph, selectedNode]);

  // Match clicked argument node to proposal argument for snippet inspection
  const matchedArgument = useMemo(() => {
    if (!selectedNode || !proposal) return null;
    return (
      proposal.arguments.find(
        (a) =>
          selectedNode.label.toLowerCase().includes(a.name.toLowerCase()) ||
          selectedNode.id.toLowerCase().includes(a.name.toLowerCase())
      ) ?? null
    );
  }, [selectedNode, proposal]);

  return (
    <main className="min-h-screen bg-[#06070B] px-6 py-8 max-w-6xl mx-auto flex flex-col gap-6">
      {/* Top Bar */}
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-paper/10 pb-5">
        <div className="flex flex-col gap-2">
          <div className="flex items-center gap-3 font-mono text-xs">
            <Link href="/proposals" className="text-paper/55 hover:text-amber transition-colors">
              ← Proposal Inbox
            </Link>
            <span className="text-paper/20">/</span>
            <span className="uppercase tracking-widest text-amber">Provenance Lens</span>
          </div>

          <h1 className="font-display text-2xl font-medium tracking-tight text-paper md:text-3xl">
            {proposal ? humanizeTool(proposal.tool) : `Proposal ${proposalId}`}
          </h1>

          {proposal && (
            <p className="font-body text-sm text-paper/65 max-w-2xl">{proposal.summary}</p>
          )}
        </div>

        {proposal && (
          <div className="flex flex-col items-end gap-2">
            <div className="flex items-center gap-2 flex-wrap">
              <TierBadge tier={proposal.tier} />
              <DecisionBadge decision={proposal.decision} />
              <StatusBadge status={proposal.status} />
            </div>
            <div className="font-mono text-[11px] text-paper/45">
              {proposal.rule_id} · {cutCount} cut edge{cutCount === 1 ? "" : "s"}
            </div>
          </div>
        )}
      </div>

      {error && (
        <div className="rounded-sm border border-block/40 bg-block/10 text-paper p-4 flex items-center justify-between">
          <span className="font-mono text-xs">{error}</span>
          <button
            onClick={load}
            className="font-display text-xs uppercase tracking-wider underline text-amber"
          >
            Retry
          </button>
        </div>
      )}

      {!graph && !error && (
        <p className="font-mono text-xs text-paper/50">Loading provenance graph...</p>
      )}

      {graph && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Interactive React Flow Canvas */}
          <section className="lg:col-span-8 rounded-sm border border-paper/12 bg-[#080A11] overflow-hidden flex flex-col">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-paper/10 bg-[#0F1320] px-4 py-2.5 font-mono text-[11px] text-paper/60">
              <span>Click any node or edge to inspect lineage</span>
              <div className="flex items-center gap-3">
                <span className="text-rail">■ Trusted</span>
                <span className="text-amber">■ Derived</span>
                <span className="text-block">■ Untrusted / Cut</span>
              </div>
            </div>

            <div className="h-[520px] w-full">
              <ReactFlow
                nodes={flowNodes}
                edges={flowEdges}
                fitView
                fitViewOptions={{ padding: 0.25 }}
                onNodeClick={(_, node) => {
                  const found = graph.nodes.find((n) => n.id === node.id) ?? null;
                  setSelectedNode(found);
                  setSelectedEdge(null);
                }}
                onEdgeClick={(_, edge) => {
                  const found =
                    graph.edges.find((e) => e.from === edge.source && e.to === edge.target) ??
                    null;
                  setSelectedEdge(found);
                  setSelectedNode(null);
                }}
                proOptions={{ hideAttribution: true }}
              >
                <Background color="rgba(250,246,236,0.08)" gap={20} />
                <Controls className="!bg-[#0B0E17] !border-paper/15 !text-paper" />
                <MiniMap
                  nodeColor={(n) => {
                    const found = graph.nodes.find((x) => x.id === n.id);
                    return found ? TRUST_STYLE[found.trust]?.hex ?? "#94A3B8" : "#94A3B8";
                  }}
                  maskColor="rgba(6, 7, 11, 0.75)"
                  style={{ backgroundColor: "#0B0E17", border: "1px solid rgba(250,246,236,0.12)" }}
                />
              </ReactFlow>
            </div>
          </section>

          {/* Right Inspector Panel */}
          <aside className="lg:col-span-4 rounded-sm border border-paper/12 bg-[#0B0E17] p-5 flex flex-col gap-4 self-start">
            <div className="border-b border-paper/10 pb-3">
              <span className="font-mono text-[10px] uppercase tracking-[0.2em] text-amber">
                Node / Edge Inspector
              </span>
              <h2 className="mt-1 font-display text-lg font-medium text-paper">
                {selectedNode
                  ? KIND_LABEL[selectedNode.kind]
                  : selectedEdge
                  ? selectedEdge.cut
                    ? "Cut Provenance Edge"
                    : "Provenance Edge"
                  : "Select an Element"}
              </h2>
            </div>

            {!selectedNode && !selectedEdge && (
              <p className="font-body text-sm text-paper/55 leading-relaxed">
                Click any node in the graph to inspect its trust classification, source ID, and
                associated argument value, or click a red dashed edge to see why Handrail cut the
                data flow.
              </p>
            )}

            {selectedNode && (
              <div className="flex flex-col gap-3 font-mono text-xs">
                <div className="rounded-sm border border-paper/10 bg-[#06070B] p-3">
                  <div className="text-[10px] uppercase text-paper/45">Node ID</div>
                  <div className="mt-1 text-paper break-all">{selectedNode.id}</div>
                </div>

                <div className="rounded-sm border border-paper/10 bg-[#06070B] p-3">
                  <div className="text-[10px] uppercase text-paper/45">Label</div>
                  <div className="mt-1 text-paper break-words">{selectedNode.label}</div>
                </div>

                <div className="rounded-sm border border-paper/10 bg-[#06070B] p-3 flex items-center justify-between">
                  <span className="text-[10px] uppercase text-paper/45">Trust Level</span>
                  <span
                    style={{
                      color: TRUST_STYLE[selectedNode.trust]?.badgeText,
                      backgroundColor: TRUST_STYLE[selectedNode.trust]?.badgeBg,
                    }}
                    className="rounded-sm px-2 py-0.5 font-semibold uppercase"
                  >
                    {selectedNode.trust}
                  </span>
                </div>

                {matchedArgument && (
                  <div className="rounded-sm border border-amber/30 bg-[#06070B] p-3 flex flex-col gap-2">
                    <div className="text-[10px] uppercase text-amber">
                      Matched Argument ({matchedArgument.name})
                    </div>
                    <div className="text-paper/85 break-words">
                      Value:{" "}
                      {typeof matchedArgument.value === "string"
                        ? matchedArgument.value
                        : JSON.stringify(matchedArgument.value)}
                    </div>
                    {matchedArgument.snippet && (
                      <div className="border-t border-paper/10 pt-2 text-paper/65 whitespace-pre-wrap break-words">
                        Snippet: {matchedArgument.snippet}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}

            {selectedEdge && (
              <div className="flex flex-col gap-3 font-mono text-xs">
                <div className="rounded-sm border border-paper/10 bg-[#06070B] p-3">
                  <div className="text-[10px] uppercase text-paper/45">Flow</div>
                  <div className="mt-1 text-paper break-all">
                    {selectedEdge.from} → {selectedEdge.to}
                  </div>
                </div>

                <div
                  className={`rounded-sm border p-3 ${
                    selectedEdge.cut
                      ? "border-block/50 bg-block/10 text-block"
                      : "border-approve/40 bg-approve/10 text-approve"
                  }`}
                >
                  <div className="text-[10px] uppercase font-semibold">
                    {selectedEdge.cut ? "Boundary Cut" : "Allowed Flow"}
                  </div>
                  <div className="mt-1 text-paper/85">
                    {selectedEdge.reason ??
                      (selectedEdge.cut
                        ? "Blocked by Handrail sink policy."
                        : "Data passed without policy cut.")}
                  </div>
                </div>
              </div>
            )}
          </aside>
        </div>
      )}
    </main>
  );
}