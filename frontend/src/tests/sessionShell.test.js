import "@testing-library/jest-dom";
import { fireEvent, render, screen } from "@testing-library/react";
import App from "app/App";
import { ACCOUNT_TYPE } from "utils/consts";
import { getRole } from "utils/auth.service";

jest.mock("utils/auth.service", () => ({
  getRole: jest.fn(),
  getLoginPath: jest.fn(),
  hasPendingOAuthRedirect: jest.fn(),
  consumeNextParam: jest.fn(),
}));
jest.mock("utils/api", () => ({ fetchAccounts: async () => [] }));
jest.mock("utils/translations", () => ({ getAntdLocale: () => undefined }));
jest.mock("utils/i18n", () => ({ language: "en-US" }));
jest.mock("axios", () => ({ create: () => ({}) }));
jest.mock(
  "antd-img-crop",
  () =>
    ({ children }) =>
      children
);
jest.mock("utils/socket", () => ({}));
jest.mock("utils/fireauth", () => ({}));
jest.mock("react-redux", () => ({
  useSelector: (select) => select({ user: {} }),
}));
jest.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key) => key, i18n: { language: "en-US" } }),
}));
jest.mock("components/SocketComponent", () => () => null);
jest.mock("components/Initiator", () => () => null);
jest.mock("components/MeetingPanel", () => () => null);
jest.mock("components/NavigationHeader", () => () => null);
jest.mock("components/NavigationSider", () => () => null);
jest.mock("components/pages/HomeLayout", () => ({ children }) => (
  <>{children}</>
));
jest.mock("components/pages/Login", () => () => <div>Login form</div>);
jest.mock("components/pages/MenteeAppointments", () => {
  const { useHistory } = require("react-router-dom");
  const { getRole } = require("utils/auth.service");
  return function AppointmentsFixture() {
    const history = useHistory();
    return (
      <button
        onClick={() => {
          getRole.mockReturnValue(null);
          history.replace("/login");
        }}
      >
        Expire session
      </button>
    );
  };
});

test("the application shows the public shell when appointments redirects to login", async () => {
  window.history.replaceState(null, "", "/mentee-appointments");
  getRole.mockReturnValue(ACCOUNT_TYPE.MENTEE);
  render(<App />);
  const appointments = screen.getByRole("button", { name: "Expire session" });
  expect(appointments).toBeVisible();

  fireEvent.click(appointments);

  expect(await screen.findByText("Login form")).toBeVisible();
  expect(window.location.pathname).toBe("/login");
});
