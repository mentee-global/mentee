import React from "react";
import { render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route } from "react-router-dom";
import ApplicationForm from "components/pages/ApplicationForm";
import Training from "components/pages/Training";
import BuildProfile from "components/pages/BuildProfile";
import { ACCOUNT_TYPE } from "utils/consts";

jest.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key) => key }),
  Trans: ({ children }) => children,
}));
jest.mock("components/LanguageDropdown", () => () => <button>Language</button>);
jest.mock("components/pages/MenteeApplication", () => () => null);
jest.mock("components/pages/MentorApplication", () => () => null);
jest.mock("components/pages/MenteeProfileForm", () => () => null);
jest.mock("components/pages/MentorProfileForm", () => () => null);
jest.mock("components/PartnerProfileForm", () => () => null);
jest.mock("components/TrainingList", () => () => null);
jest.mock("utils/auth.service", () => ({}));
jest.mock("utils/api", () => ({
  checkStatusByEmail: async () => ({ inFirebase: true }),
}));

const pages = [
  ["/application-form", ApplicationForm],
  ["/application-training", Training],
  ["/build-profile", BuildProfile],
];

test.each([
  ...pages,
  ...pages.map(([path, Page]) => ["/n50" + path, Page]),
  ["/campus/invite/n50-example", BuildProfile, { name: "Example Campus" }],
])(
  "shows program context and controls on %s",
  async (pathname, Page, hub = null) => {
    const state = hub
      ? {}
      : {
          role: ACCOUNT_TYPE.MENTEE,
          email: "example@example.invalid",
          applicationData: {},
        };
    render(
      <MemoryRouter initialEntries={[{ pathname, state }]}>
        <Route path={hub ? "/campus/invite/:inviteKey" : pathname}>
          <Page hub_user={hub} />
        </Route>
      </MemoryRouter>
    );
    const header = within(await screen.findByRole("banner"));
    expect(header.getByText("MENTEE")).toBeTruthy();
    expect(Boolean(header.queryByAltText("N50"))).toBe(
      pathname.startsWith("/n50/")
    );
    if (hub) expect(header.getByText(hub.name)).toBeTruthy();
    expect(
      header.getByRole("link", { name: /common.back/ }).getAttribute("href")
    ).toBe("/");
    expect(header.getByRole("button", { name: "Language" })).toBeTruthy();
  }
);
