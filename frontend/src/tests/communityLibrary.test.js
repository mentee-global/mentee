import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import CommunityLibrary from "components/pages/CommunityLibrary";
import { getCommunityLibraries } from "utils/api";

const mockGet = jest.fn();
const mockUser = { _id: { $oid: "demo" } };

jest.mock("axios", () => ({
  create: () => ({ get: (...args) => mockGet(...args) }),
}));
jest.mock("utils/auth.service", () => ({ getUserIdToken: async () => null }));
jest.mock("utils/i18n", () => ({ language: "pt-BR" }));
jest.mock("utils/api", () => ({
  ...jest.requireActual("utils/api"),
  getCommunityLibraries: jest.fn(),
  fetchPartners: async () => [],
}));
jest.mock("react-redux", () => ({
  useSelector: () => ({ user: mockUser }),
}));
jest.mock("components/UpdateCommunityLibraryModal", () => () => null);

beforeAll(() => {
  window.matchMedia = () => ({
    matches: false,
    addListener: jest.fn(),
    removeListener: jest.fn(),
  });
  URL.createObjectURL = jest.fn(() => "blob:demo");
  URL.revokeObjectURL = jest.fn();
});

afterEach(() => {
  document.querySelectorAll("a[download]").forEach((link) => link.remove());
  jest.restoreAllMocks();
});

it.each([
  [{ "pt-BR": "demo-file" }, "pt-BR"],
  [{ "pt-BR": null }, "en-US"],
  [undefined, "en-US"],
])(
  "downloads the library file with translations %j using %s",
  async (translations, lang) => {
    const download = jest
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});
    getCommunityLibraries.mockResolvedValue([
      { id: "guide", file_name: "guide.pdf", translations },
    ]);
    mockGet.mockResolvedValue({ data: new Blob(["demo"]) });
    render(
      <MemoryRouter>
        <CommunityLibrary />
      </MemoryRouter>
    );
    const file = await screen.findByText("guide.pdf");
    const navigates = fireEvent.click(file);
    await waitFor(() => expect(mockGet).toHaveBeenCalledTimes(1));
    const [path, config] = mockGet.mock.calls[0];
    expect(path).toBe("/training/libraryFile/guide");
    expect(typeof config.params.lang).toBe("string");
    expect(config.params.lang).toBe(lang);
    expect(navigates).toBe(false);
    expect(download).toHaveBeenCalledTimes(1);
    expect(download.mock.instances[0].download).toBe("guide.pdf");
  }
);
