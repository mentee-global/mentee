import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route } from "react-router-dom";
import AdminDataTable from "components/AdminDataTable";
import Apply from "components/pages/Apply";
import ApplicationForm from "components/pages/ApplicationForm";
import { ACCOUNT_TYPE, N50_ID } from "utils/consts";
import {
  checkStatusByEmail,
  createApplication,
  fetchPartners,
  getApplicationStatus,
} from "utils/api";
import { loadDraft } from "utils/formDraft";

jest.mock("components/LanguageDropdown", () => () => null);
jest.mock(
  "antd-img-crop",
  () =>
    ({ children }) =>
      children
);
jest.mock("react-redux", () => ({ useSelector: () => ({}) }));
jest.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key) => key }),
  Trans: ({ children }) => children,
}));
jest.mock("utils/formDraft", () => ({
  loadDraft: jest.fn(),
  saveDraft: jest.fn(),
  clearDraft: jest.fn(),
}));
jest.mock("utils/api", () => ({
  checkStatusByEmail: jest.fn(),
  getApplicationStatus: jest.fn(),
  createApplication: jest.fn(),
  fetchAccounts: async () => [],
  fetchPartners: jest.fn(),
  getAllcountries: async () => ({ countries: [] }),
}));

const partners = [
  { _id: { $oid: "first" }, organization: "First partner" },
  { _id: { $oid: "second" }, organization: "Second partner" },
  { _id: { $oid: N50_ID }, organization: "N50 partner" },
];
const matchMedia = window.matchMedia;
beforeEach(() => {
  jest.clearAllMocks();
  window.matchMedia = jest.fn(() => ({
    matches: false,
    addListener: jest.fn(),
    removeListener: jest.fn(),
  }));
  checkStatusByEmail.mockResolvedValue({});
  getApplicationStatus.mockResolvedValue({ ok: true });
  createApplication.mockResolvedValue({ ok: true });
  fetchPartners.mockResolvedValue(partners);
  loadDraft.mockReturnValue({
    firstName: "Test",
    lastName: "Applicant",
    immigrantStatus: ["I am an immigrant"],
    country: "Canada",
    genderIdentification: "man",
    language: ["French"],
    topics: ["Writing"],
    workstate: ["I work part-time."],
    socialMedia: "no",
    partner: "first",
  });
});

afterAll(() => {
  window.matchMedia = matchMedia;
});

async function start(url) {
  render(
    <MemoryRouter initialEntries={[url]}>
      <Route exact path={["/apply", "/n50/apply"]}>
        <Apply />
      </Route>
      <Route exact path={["/application-form", "/n50/application-form"]}>
        <ApplicationForm />
      </Route>
    </MemoryRouter>
  );
  fireEvent.change(screen.getByLabelText("common.email"), {
    target: { value: "applicant@example.test" },
  });
  fireEvent.click(screen.getByText("common.submit"));
  fireEvent.click(await screen.findByText("common.continue"));
}

it("offers copyable application links for partners, excluding hub accounts", () => {
  const hub = { _id: { $oid: "hub" }, hub_id: "owner", organization: "Hub" };
  render(<AdminDataTable isPartner data={[...partners, hub]} />);
  const links = screen
    .getAllByRole("link", { name: "Apply as mentee" })
    .map((link) => link.href);
  expect(links).toEqual([
    window.location.origin + "/apply?partner=first",
    window.location.origin + "/apply?partner=second",
    window.location.origin + "/n50/apply?partner=" + N50_ID,
  ]);
});

it.each([
  ["/apply?partner=second&role=1", "Second partner", "second", true],
  ["/apply?role=2", "First partner", "first", false],
  ["/n50/apply?role=2", "N50 partner", N50_ID, true],
])(
  "preserves the right affiliation through %s and draft restoration",
  async (url, label, id, locked) => {
    await start(url);
    await screen.findByText(label);
    expect(screen.getByLabelText("commonApplication.partner").disabled).toBe(
      locked
    );
    fireEvent.click(screen.getByText("common.submit"));
    await waitFor(() =>
      expect(createApplication).toHaveBeenCalledWith(
        expect.objectContaining({
          role: ACCOUNT_TYPE.MENTEE,
          partner: id,
          name: "Test Applicant",
        })
      )
    );
  }
);

it.each(["missing", "", "first&partner=second"])(
  "blocks unavailable or ambiguous partner %s",
  async (id) => {
    await start("/apply?partner=" + id);
    await screen.findByText("commonApplication.invalidPartnerLink");
    expect(screen.queryByText("common.submit")).toBeNull();
    expect(createApplication).not.toHaveBeenCalled();
  }
);
