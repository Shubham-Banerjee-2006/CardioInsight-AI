import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { AxiosError } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Button, EmptyState, ErrorState, Pagination } from "@/components/ui";
import { ProbabilityGauge } from "@/components/charts";
import ResultView from "@/components/ResultView";
import { ToastProvider } from "@/context/ToastContext";
import { AuthProvider } from "@/context/AuthContext";
import { LoginPage, RegisterPage } from "@/pages/AuthPages";
import { toFriendlyError } from "@/lib/api";
import { buildAssessmentSchema } from "@/lib/schema";
import { fmtNum, formatFeatureValue, pct } from "@/lib/format";
import type { FormSchema, Prediction } from "@/lib/types";

vi.mock("@/lib/api", async (orig) => {
  const real = await orig<typeof import("@/lib/api")>();
  return { ...real, api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn(), interceptors: { request: { use: vi.fn() }, response: { use: vi.fn() } } } };
});
import { api } from "@/lib/api";

const schema: FormSchema = {
  steps: [{ id: "a", title: "A", fields: ["age", "sex"] }],
  features: {
    age: { label: "Age", type: "numeric", unit: "years", min: 20, max: 80, step: 1, help: "" },
    sex: { label: "Sex", type: "binary", values: { "0": "Female", "1": "Male" }, help: "" },
    stress: { label: "Stress", type: "numeric", unit: "1–10", min: 1, max: 10, step: 1, help: "" },
  },
};
const prediction: Prediction = {
  id: "abc", saved: true, created_at: "2026-12-18T10:00:00Z", probability: 0.62, probability_display: "62.0%", prediction: 1,
  prediction_label: "Positive model output", threshold: 0.44, model_version: "1.0.0", model_name: "Logistic Regression",
  inputs: { age: 61, sex: 1, stress: 7 }, disclaimer: "d", emergency_notice: "If you have chest pain, seek help.",
  explanation: { method: "SHAP", units: "log-odds", base_value: -0.1, note: "n", contributions: [
    { feature: "age", label: "Age", value_display: "61 years", shap: 0.8, direction: "increases", sentence: "Age (61 years) raised the model's estimate." },
    { feature: "sex", label: "Sex", value_display: "Male", shap: -0.3, direction: "decreases", sentence: "Sex (Male) lowered the model's estimate." }] },
};

const wrap = (ui: React.ReactElement) => render(<MemoryRouter><ToastProvider><AuthProvider>{ui}</AuthProvider></ToastProvider></MemoryRouter>);
beforeEach(() => { vi.clearAllMocks(); (api.get as ReturnType<typeof vi.fn>).mockRejectedValue(new Error("not signed in")); });

describe("ui kit", () => {
  it("Button shows a spinner and is disabled while loading", () => {
    render(<Button loading>Save</Button>);
    expect(screen.getByRole("button", { name: "Save" })).toBeDisabled();
  });
  it("EmptyState and ErrorState render messages and retry", async () => {
    const retry = vi.fn();
    render(<><EmptyState title="Nothing here" text="Add something" /><ErrorState message="Boom" onRetry={retry} /></>);
    expect(screen.getByText("Nothing here")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Boom");
    await userEvent.click(screen.getByRole("button", { name: /try again/i }));
    expect(retry).toHaveBeenCalled();
  });
  it("Pagination disables bounds and reports changes", async () => {
    const on = vi.fn();
    render(<Pagination page={1} pageSize={10} total={25} onChange={on} />);
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(on).toHaveBeenCalledWith(2);
    expect(screen.getByText(/Page 1 of 3/)).toBeInTheDocument();
  });
});

describe("validation schema built from server metadata", () => {
  const s = buildAssessmentSchema(schema);
  it("accepts valid values", () => expect(s.safeParse({ age: 40, sex: 1, stress: 5 }).success).toBe(true));
  it("rejects out-of-range, fractional, missing and invalid option values", () => {
    expect(s.safeParse({ age: 19, sex: 1, stress: 5 }).success).toBe(false);
    expect(s.safeParse({ age: 40.5, sex: 1, stress: 5 }).success).toBe(false);
    expect(s.safeParse({ sex: 1, stress: 5 }).success).toBe(false);
    expect(s.safeParse({ age: 40, sex: 3, stress: 5 }).success).toBe(false);
    const r = s.safeParse({ age: 90, sex: 1, stress: 5 });
    expect(!r.success && r.error.issues[0].message).toMatch(/at most 80 years/);
  });
});

describe("formatting", () => {
  it("formats probabilities, numbers and feature values", () => {
    expect(pct(0.1234)).toBe("12.3%"); expect(pct(0.0001)).toBe("<0.1%"); expect(pct(0.9999)).toBe(">99.9%");
    expect(fmtNum(0.96234, 3)).toBe("0.962"); expect(fmtNum(null)).toBe("-");
    expect(formatFeatureValue(schema.features.sex, 1)).toBe("Male");
    expect(formatFeatureValue(schema.features.age, 61)).toBe("61 years");
    expect(formatFeatureValue(schema.features.stress, 7)).toBe("7 (scale 1–10)");
  });
});

describe("error mapping", () => {
  it("maps API errors, field errors, rate limits and network failures to friendly messages", () => {
    const mk = (status: number, data: unknown, headers: Record<string, string> = {}) => new AxiosError("x", "E", undefined, undefined, { status, data, headers, statusText: "", config: {} as never });
    expect(toFriendlyError(mk(401, { detail: "Nope" })).message).toBe("Nope");
    expect(toFriendlyError(mk(422, { detail: "Fix", fields: { age: "bad" } })).fields).toEqual({ age: "bad" });
    expect(toFriendlyError(mk(429, { detail: "Slow down" }, { "retry-after": "30" })).message).toContain("30s");
    expect(toFriendlyError(new AxiosError("net", "ERR_NETWORK")).message).toMatch(/Cannot reach the server/);
  });
});

describe("result view and gauge", () => {
  it("shows emergency notice, classification, contributions, and the not-a-diagnosis caveat", () => {
    render(<MemoryRouter><ResultView result={prediction} schema={schema} /></MemoryRouter>);
    expect(screen.getByRole("note")).toHaveTextContent(/chest pain/);
    expect(screen.getByText("Positive model output")).toBeInTheDocument();
    expect(screen.getByText("Age (61 years) raised the model's estimate.")).toBeInTheDocument();
    expect(screen.getByText("Sex (Male) lowered the model's estimate.")).toBeInTheDocument();
    expect(screen.getAllByText(/not a diagnosis/i).length).toBeGreaterThan(0);
    expect(screen.getByText("Saved to your private history")).toBeInTheDocument();
  });
  it("labels unsaved results as not stored", () => {
    render(<MemoryRouter><ResultView result={{ ...prediction, saved: false, id: null }} schema={schema} /></MemoryRouter>);
    expect(screen.getByText(/Not stored/)).toBeInTheDocument();
  });
  it("gauge is accessible", () => {
    render(<ProbabilityGauge probability={0.62} threshold={0.44} display="62.0%" />);
    expect(screen.getByLabelText(/Model estimate 62.0%. Decision threshold 44 percent/)).toBeInTheDocument();
  });
});

describe("auth forms", () => {
  it("login validates fields client-side", async () => {
    wrap(<LoginPage />);
    await userEvent.click(await screen.findByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Enter a valid email address")).toBeInTheDocument();
    expect(screen.getByText("Enter your password")).toBeInTheDocument();
    expect(api.post).not.toHaveBeenCalled();
  });
  it("login surfaces a server error without leaking details", async () => {
    (api.post as ReturnType<typeof vi.fn>).mockRejectedValue(new AxiosError("x", "E", undefined, undefined, { status: 401, data: { detail: "Incorrect email or password." }, headers: {}, statusText: "", config: {} as never }));
    wrap(<LoginPage />);
    await userEvent.type(await screen.findByLabelText("Email"), "a@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "whatever1234");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Incorrect email or password.")).toBeInTheDocument();
  });
  it("register requires terms and a strong password", async () => {
    wrap(<RegisterPage />);
    await userEvent.type(await screen.findByLabelText("Full name"), "Ann Lee");
    await userEvent.type(screen.getByLabelText("Email"), "ann@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "short");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    await waitFor(() => expect(screen.getByText("At least 10 characters")).toBeInTheDocument());
    expect(screen.getByText("You must accept the terms to continue")).toBeInTheDocument();
    expect(api.post).not.toHaveBeenCalled();
  });
});
