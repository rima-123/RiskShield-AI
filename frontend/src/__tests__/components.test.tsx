import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi, afterEach } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { FactorBars, RiskBadge, Badge, Empty, ErrorBox, ScoreRing } from "../components/ui";
import { levelOf, usd, title, pct } from "../lib/format";
import { api, ApiError, qs } from "../lib/api";

describe("format helpers", () => {
  it("maps scores to documented levels", () => {
    expect(levelOf(0)).toBe("low"); expect(levelOf(29.9)).toBe("low");
    expect(levelOf(30)).toBe("medium"); expect(levelOf(69.9)).toBe("medium");
    expect(levelOf(70)).toBe("high"); expect(levelOf(100)).toBe("high");
  });
  it("formats currency, titles and percentages", () => {
    expect(usd(1234.5)).toBe("$1,234.50"); expect(usd(null)).toBe("n/a"); expect(usd(99.6, 0)).toBe("$100");
    expect(title("account_takeover")).toBe("Account Takeover"); expect(pct(12.345)).toBe("12.3%");
  });
  it("builds query strings and skips empty values", () => {
    expect(qs({ a: "x", b: "", c: undefined, d: 0, e: false, f: true })).toBe("?a=x&d=0&f=true");
    expect(qs({})).toBe("");
  });
});

describe("UI components", () => {
  it("RiskBadge shows level and rounded score, or unscored", () => {
    const { rerender } = render(<RiskBadge level="high" score={82.4} />);
    expect(screen.getByText("HIGH")).toBeInTheDocument(); expect(screen.getByText("82")).toBeInTheDocument();
    rerender(<RiskBadge level={null} />); expect(screen.getByText("unscored")).toBeInTheDocument();
  });
  it("FactorBars renders each factor with points and evidence", () => {
    render(<FactorBars factors={[{ key: "burst", label: "Rapid burst", points: 20, evidence: "5 transactions in 10 minutes" }, { key: "ml_anomaly", label: "Anomaly model", points: 6.5, evidence: "unusual pattern" }]} />);
    expect(screen.getByText("Rapid burst")).toBeInTheDocument(); expect(screen.getByText(/\+20 pts/)).toBeInTheDocument();
    expect(screen.getByText(/\+6.5 pts/)).toBeInTheDocument(); expect(screen.getByText("5 transactions in 10 minutes")).toBeInTheDocument();
  });
  it("FactorBars shows an explanatory empty state", () => {
    render(<FactorBars factors={[]} />); expect(screen.getByText(/No risk factors triggered/)).toBeInTheDocument();
  });
  it("ScoreRing displays the rounded score", () => {
    render(<ScoreRing score={73.4} level="high" />); expect(screen.getByText("73")).toBeInTheDocument();
  });
  it("Empty and ErrorBox render messages, and ErrorBox retry fires", () => {
    const retry = vi.fn();
    render(<MemoryRouter><Empty title="Nothing here" hint="Try later" /><ErrorBox message="boom" retry={retry} /></MemoryRouter>);
    expect(screen.getByText("Nothing here")).toBeInTheDocument(); expect(screen.getByText(/boom/)).toBeInTheDocument();
    screen.getByRole("button").click(); expect(retry).toHaveBeenCalled();
  });
  it("Badge renders children", () => { render(<Badge tone="ok">fine</Badge>); expect(screen.getByText("fine")).toBeInTheDocument(); });
});

describe("api client", () => {
  afterEach(() => vi.restoreAllMocks());
  it("returns parsed JSON on success", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ ok: 1 }), { status: 200, headers: { "content-type": "application/json" } })));
    await expect(api.get("/api/x")).resolves.toEqual({ ok: 1 });
  });
  it("throws ApiError with server detail on 422", async () => {
    vi.stubGlobal("fetch", vi.fn().mockImplementation(async () => new Response(JSON.stringify({ detail: "amount must be positive" }), { status: 422, headers: { "content-type": "application/json" } })));
    await expect(api.post("/api/x", {})).rejects.toBeInstanceOf(ApiError);
    await expect(api.post("/api/x", {})).rejects.toThrow(/amount must be positive/);
  });
  it("throws a friendly error when the network fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fail")));
    await expect(api.get("/api/x")).rejects.toThrow(/Cannot reach/);
  });
});
