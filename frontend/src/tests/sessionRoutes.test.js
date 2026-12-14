import { act, render, screen } from "@testing-library/react";
import { MemoryRouter, useHistory } from "react-router-dom";
import PublicRoute from "components/PublicRoute";
import PrivateRoute from "components/PrivateRoute";
import { ACCOUNT_TYPE } from "utils/consts";
import { consumeNextParam, getRole } from "utils/auth.service";

jest.mock("utils/auth.service", () => ({
  getRole: jest.fn(),
  getLoginPath: jest.fn(),
  hasPendingOAuthRedirect: jest.fn(),
  consumeNextParam: jest.fn(),
}));

function CaptureHistory({ onHistory }) {
  onHistory(useHistory());
  return null;
}

test("an expired session can reach login without bouncing back to appointments", () => {
  getRole.mockReturnValue(ACCOUNT_TYPE.MENTEE);
  let history;
  render(
    <MemoryRouter initialEntries={["/mentee-appointments"]}>
      <CaptureHistory onHistory={(value) => (history = value)} />
      <PublicRoute path="/login">
        <span>Login form</span>
      </PublicRoute>
      <PrivateRoute path="/mentee-appointments">
        <span>Appointments page</span>
      </PrivateRoute>
    </MemoryRouter>
  );
  expect(screen.getByText("Appointments page")).toBeTruthy();

  act(() => {
    getRole.mockReturnValue(null);
    history.replace("/login");
  });
  expect(history.location.pathname).toBe("/login");
  expect(screen.getByText("Login form")).toBeTruthy();
});

test("an authenticated user opening login is still sent to their dashboard", () => {
  getRole.mockReturnValue(ACCOUNT_TYPE.MENTEE);
  render(
    <MemoryRouter initialEntries={["/login"]}>
      <PublicRoute path="/login">
        <span>Login form</span>
      </PublicRoute>
      <PrivateRoute path="/mentee-appointments">
        <span>Appointments page</span>
      </PrivateRoute>
    </MemoryRouter>
  );
  expect(screen.getByText("Appointments page")).toBeTruthy();
  expect(screen.queryByText("Login form")).toBeNull();
});

test("an OAuth continuation can still open login with a remembered role", () => {
  getRole.mockReturnValue(ACCOUNT_TYPE.MENTEE);
  consumeNextParam.mockReturnValue("/oauth/authorize");
  render(
    <MemoryRouter initialEntries={["/login?next=%2Foauth%2Fauthorize"]}>
      <PublicRoute path="/login">
        <span>Login form</span>
      </PublicRoute>
    </MemoryRouter>
  );
  expect(consumeNextParam).toHaveBeenCalledWith("?next=%2Foauth%2Fauthorize");
  expect(screen.getByText("Login form")).toBeTruthy();
});
