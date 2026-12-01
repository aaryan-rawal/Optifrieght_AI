import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { PhoneVerificationPanel } from "../components/PhoneVerificationPanel";
import type { User } from "../api/types";

const mocks = vi.hoisted(() => ({
  startPhoneChange: vi.fn(),
  verifyPhoneChange: vi.fn(),
  updateUser: vi.fn(),
}));

vi.mock("../api/client", () => ({
  api: {
    startPhoneChange: mocks.startPhoneChange,
    verifyPhoneChange: mocks.verifyPhoneChange,
  },
}));

const currentUser: User = {
  id: "user-1",
  email: "user@example.com",
  phone: "+919876543210",
  phone_verified: true,
  name: "Test User",
  role: "client",
  tier: "basic",
};

describe("PhoneVerificationPanel", () => {
  beforeEach(() => {
    mocks.startPhoneChange.mockReset().mockResolvedValue({
      challenge_id: "challenge-id",
      expires_in_seconds: 300,
      resend_after_seconds: 60,
      delivery_status: "pending",
    });
    mocks.verifyPhoneChange.mockReset().mockResolvedValue({
      ...currentUser,
      phone: "+919876543211",
      phone_verified: true,
    });
    mocks.updateUser.mockReset();
  });

  it("uses the server challenge to update the verified account phone", async () => {
    render(
      <PhoneVerificationPanel
        token="session-token"
        user={currentUser}
        updateUser={mocks.updateUser}
      />,
    );

    fireEvent.change(screen.getByLabelText("New phone number"), {
      target: { value: "9876543211" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send phone verification code" }));

    await waitFor(() => {
      expect(mocks.startPhoneChange).toHaveBeenCalledWith("session-token", "9876543211");
    });
    expect(await screen.findByLabelText("6-digit OTP")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("6-digit OTP"), {
      target: { value: "123456" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Verify new phone" }));

    await waitFor(() => {
      expect(mocks.verifyPhoneChange).toHaveBeenCalledWith("session-token", {
        challenge_id: "challenge-id",
        otp: "123456",
      });
      expect(mocks.updateUser).toHaveBeenCalledWith({
        ...currentUser,
        phone: "+919876543211",
        phone_verified: true,
      });
    });
  });
});
