import React from "react";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { AxiosError, AxiosHeaders } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "@/context/ToastContext";
import { AuthProvider } from "@/context/AuthContext";
import { LoginPage, RegisterPage, VerifyEmailPage } from "@/pages/AuthPages";
import DashboardPage from "@/pages/DashboardPage";
import { toFriendlyError } from "@/lib/api";

vi.mock("@/lib/api", async (orig) => {
  const real = await orig<typeof import("@/lib/api")>();
  return { ...real, api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn(), interceptors: { request: { use: vi.fn() }, response: { use: vi.fn() } } } };
});
import { api } from "@/lib/api";

const get = api.get as unknown as ReturnType<typeof vi.fn>;
const post = api.post as unknown as ReturnType<typeof vi.fn>;
const user = (over = {}) => ({ id: "u1", email: "a@example.com", full_name: "Ann Example", role: "USER", email_verified: false, has_password: true,
  google_linked: false, store_assessments_consent: false, created_at: "2026-01-01T00:00:00Z", last_login_at: null, ...over });
const apiError = (status: number, detail: string, code?: string) => {
  const headers = new AxiosHeaders(code ? { "x-error-code": code } : {});
  return new AxiosError("fail", "ERR", undefined, undefined, { status, data: { detail }, statusText: "", headers, config: { headers } as never });
};
const wrap = (ui: React.ReactNode, path = "/", strict = false) => {
  const tree = <ToastProvider><AuthProvider><MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter></AuthProvider></ToastProvider>;
  return render(strict ? <React.StrictMode>{tree}</React.StrictMode> : tree);
};

beforeEach(() => { get.mockReset(); post.mockReset(); });

describe("toFriendlyError", () => {
  it("exposes the machine-readable error code", () => {
    expect(toFriendlyError(apiError(400, "expired", "token_expired")).code).toBe("token_expired");
    expect(toFriendlyError(apiError(400, "x")).code).toBeUndefined();
  });
});

describe("VerifyEmailPage", () => {
  const page = () => <Routes><Route path="/verify-email" element={<VerifyEmailPage />} /><Route path="*" element={<div>other</div>} /></Routes>;

  it("calls the single-use verify endpoint exactly once even under React StrictMode", async () => {
    get.mockRejectedValue(apiError(401, "no session"));
    post.mockResolvedValue({ data: { detail: "Email verified." } });
    wrap(page(), "/verify-email?token=abcdefghijklmnop", true);
    expect(await screen.findByText(/Your email address is verified/)).toBeInTheDocument();
    expect(post.mock.calls.filter((c) => c[0] === "/auth/verify-email")).toHaveLength(1);
  });

  it("shows the expired message and offers a new link to a signed-in unverified user", async () => {
    get.mockResolvedValue({ data: user() });
    post.mockImplementation((url: string) => url === "/auth/verify-email"
      ? Promise.reject(apiError(400, "This verification link has expired. Request a new one to continue.", "token_expired"))
      : Promise.resolve({ data: { detail: "Verification email sent. Check your inbox (and spam folder).", delivery: "sent" } }));
    wrap(page(), "/verify-email?token=abcdefghijklmnop");
    expect(await screen.findByText(/has expired/)).toBeInTheDocument();
    await userEvent.click(await screen.findByRole("button", { name: /new verification link/i }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/auth/resend-verification"));
    expect(await screen.findByText(/Verification email sent/)).toBeInTheDocument();
  });

  it("tells the user to sign in when the link is expired and nobody is signed in", async () => {
    get.mockRejectedValue(apiError(401, "no session"));
    post.mockRejectedValue(apiError(400, "This verification link has expired. Request a new one to continue.", "token_expired"));
    wrap(page(), "/verify-email?token=abcdefghijklmnop");
    expect(await screen.findByText(/Resend verification email/)).toBeInTheDocument();
  });

  it("reports an already-used link without pretending it worked", async () => {
    get.mockRejectedValue(apiError(401, "no session"));
    post.mockRejectedValue(apiError(400, "This verification link has already been used. If you already verified your email, just sign in.", "token_used"));
    wrap(page(), "/verify-email?token=abcdefghijklmnop");
    expect(await screen.findByRole("alert")).toHaveTextContent(/already been used/);
    expect(screen.queryByText(/Your email address is verified/)).toBeNull();
  });

  it("rejects a link with no token without calling the API", async () => {
    get.mockRejectedValue(apiError(401, "no session"));
    wrap(page(), "/verify-email");
    expect(await screen.findByText(/missing its token/)).toBeInTheDocument();
    expect(post).not.toHaveBeenCalled();
  });
});

describe("Dashboard resend: never claims success the server did not report", () => {
  const dash = () => <Routes><Route path="/" element={<DashboardPage />} /></Routes>;
  const stats = { total_assessments: 0, positive_outputs: 0, average_probability: null, first_assessment_at: null, recent: [], risk_distribution: [], trend: [] };
  const setup = () => get.mockImplementation((url: string) => url === "/auth/me" ? Promise.resolve({ data: user() }) : Promise.resolve({ data: stats }));

  it("success toast only when the provider accepted the email", async () => {
    setup();
    post.mockResolvedValue({ data: { detail: "Verification email sent. Check your inbox (and spam folder).", delivery: "sent" } });
    wrap(dash());
    await userEvent.click(await screen.findByRole("button", { name: /resend verification email/i }));
    expect(await screen.findByText(/Verification email sent\. Check your inbox/)).toBeInTheDocument();
  });

  it("shows the server's error (and no success text) when delivery failed", async () => {
    setup();
    post.mockRejectedValue(apiError(502, "We could not send the verification email right now. Please try again in a few minutes."));
    wrap(dash());
    await userEvent.click(await screen.findByRole("button", { name: /resend verification email/i }));
    expect(await screen.findByText(/could not send the verification email/)).toBeInTheDocument();
    expect(screen.queryByText(/Verification email sent/)).toBeNull();
  });

  it("explains development console mode instead of saying 'sent'", async () => {
    setup();
    post.mockResolvedValue({ data: { detail: "Development mode: no email provider is configured, so nothing was actually sent. The link was printed in the backend console.", delivery: "console" } });
    wrap(dash());
    await userEvent.click(await screen.findByRole("button", { name: /resend verification email/i }));
    expect(await screen.findByText(/nothing was actually sent/)).toBeInTheDocument();
  });

  it("shows the cooldown message from the server", async () => {
    setup();
    post.mockRejectedValue(apiError(429, "A verification email was sent recently. Please wait 42 seconds before requesting another."));
    wrap(dash());
    await userEvent.click(await screen.findByRole("button", { name: /resend verification email/i }));
    expect(await screen.findByText(/Please wait 42 seconds/)).toBeInTheDocument();
  });
});

describe("Registration message reflects real delivery", () => {
  const fill = async () => {
    await userEvent.type(screen.getByLabelText(/full name/i), "Ann Example");
    await userEvent.type(screen.getByLabelText(/^email/i), "ann@example.com");
    await userEvent.type(screen.getByLabelText(/^password/i), "Str0ngPassw0rd!");
    await userEvent.type(screen.getByLabelText(/confirm password/i), "Str0ngPassw0rd!");
    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.click(screen.getByRole("button", { name: /create account/i }));
  };
  const reg = () => <Routes><Route path="/" element={<RegisterPage />} /><Route path="/dashboard" element={<div>dash</div>} /></Routes>;

  it.each([
    ["sent", /We sent a verification link/],
    ["failed", /could not send the verification email/],
    ["not_configured", /could not send the verification email/],
    ["console", /no email provider is configured/],
  ])("verification_email=%s", async (status, expected) => {
    get.mockRejectedValue(apiError(401, "no session"));
    post.mockResolvedValue({ data: user({ verification_email: status }) });
    wrap(reg());
    await fill();
    expect(await screen.findByText(expected)).toBeInTheDocument();
    if (status !== "sent") expect(screen.queryByText(/We sent a verification link/)).toBeNull();
  });
});

describe("Login", () => {
  const login = () => <Routes><Route path="/" element={<LoginPage />} /></Routes>;
  const submit = async () => {
    await userEvent.type(screen.getByLabelText(/^email/i), "ann@example.com");
    await userEvent.type(screen.getByLabelText(/^password/i), "Str0ngPassw0rd!");
    await userEvent.click(screen.getByRole("button", { name: /^sign in$/i }));
  };

  it("offers to resend verification when sign-in is blocked for an unverified email", async () => {
    get.mockRejectedValue(apiError(401, "no session"));
    post.mockImplementation((url: string) => url === "/auth/login"
      ? Promise.reject(apiError(403, "Please verify your email address before signing in.", "email_not_verified"))
      : Promise.resolve({ data: { detail: "If that address belongs to an account that still needs verification, a new link has been sent." } }));
    wrap(login());
    await submit();
    await userEvent.click(await screen.findByRole("button", { name: /resend verification email/i }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/auth/resend-verification/public", { email: "ann@example.com" }));
  });

  it("does not offer resend for an ordinary wrong password", async () => {
    get.mockRejectedValue(apiError(401, "no session"));
    post.mockRejectedValue(apiError(401, "Incorrect email or password."));
    wrap(login());
    await submit();
    expect(await screen.findByText(/Incorrect email or password/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /resend verification email/i })).toBeNull();
  });

  it.each([
    ["google_cancelled", /cancelled/], ["google_expired", /expired or was already used/],
    ["google_invalid_credentials", /misconfigured/], ["google_invalid_state", /expired or was invalid/],
    ["google_not_configured", /not configured/], ["google_unavailable", /could not be reached/],
    ["google_email_unverified", /not verified/], ["account_disabled", /disabled/], ["google_failed", /Google sign-in failed/],
  ])("shows a specific message for ?error=%s", async (code, expected) => {
    get.mockRejectedValue(apiError(401, "no session"));
    wrap(login(), `/?error=${code}`);
    expect(await screen.findByRole("alert")).toHaveTextContent(expected);
  });

  it("Continue with Google is a real link to the backend OAuth start endpoint (no fake button)", async () => {
    get.mockRejectedValue(apiError(401, "no session"));
    wrap(login());
    const link = await screen.findByRole("link", { name: /continue with google/i });
    expect(link).toHaveAttribute("href", "/api/auth/google/login");
  });
});
