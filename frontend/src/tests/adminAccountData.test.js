import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import AdminAccountData from "components/pages/AdminAccountData";
import {
  downloadMentorsData,
  downloadMenteesData,
  fetchMentorsAppointments,
  fetchMenteesAppointments,
} from "utils/api";

jest.mock("utils/hooks/useAuth", () => ({
  useAuth: () => ({ onAuthStateChanged: (callback) => callback() }),
}));
jest.mock("utils/api", () => ({
  fetchAccounts: async () => [],
  downloadMentorsData: jest.fn(),
  downloadMenteesData: jest.fn(),
  fetchMentorsAppointments: jest.fn(),
  fetchMenteesAppointments: jest.fn(),
}));
jest.mock("components/UploadEmails", () => () => null);
jest.mock("components/AddGuestModal", () => () => null);
jest.mock(
  "antd-img-crop",
  () =>
    ({ children }) =>
      children
);

const profiles = [
  {
    id: "a",
    name: "Avery",
    partner: "West",
    total_sent_messages: 12,
    total_received_messages: 1,
  },
  {
    id: "b",
    name: "Bo",
    partner: "East",
    total_sent_messages: 2,
    total_received_messages: 10,
  },
  {
    id: "c",
    name: "Casey",
    partner: "",
    total_sent_messages: 0,
    total_received_messages: 2,
  },
];

const matchMedia = window.matchMedia;

beforeEach(() => {
  jest.clearAllMocks();
  window.matchMedia = jest.fn(() => ({
    matches: false,
    addListener: jest.fn(),
    removeListener: jest.fn(),
  }));
  fetchMentorsAppointments.mockResolvedValue({ mentorData: profiles });
  fetchMenteesAppointments.mockResolvedValue({ menteeData: profiles });
});

afterAll(() => {
  window.matchMedia = matchMedia;
});

it.each([
  ["Mentors", downloadMentorsData],
  ["Mentees", downloadMenteesData],
])("sorts and filters %s before export", async (tab, download) => {
  render(<AdminAccountData />);
  await screen.findByText("Avery");
  if (tab === "Mentees") {
    fireEvent.click(screen.getByText(tab));
    await waitFor(() => expect(fetchMenteesAppointments).toHaveBeenCalled());
  }

  const names = () =>
    screen.getAllByText(/^(Avery|Bo|Casey)$/).map((cell) => cell.textContent);
  fireEvent.click(screen.getByText("Total messages sent"));
  expect(names()).toEqual(["Casey", "Bo", "Avery"]);
  fireEvent.click(screen.getByText("Total messages received"));
  expect(names()).toEqual(["Avery", "Casey", "Bo"]);
  fireEvent.click(screen.getByText("Total messages received"));
  expect(names()).toEqual(["Bo", "Casey", "Avery"]);
  fireEvent.click(screen.getByText("Affiliated partner"));
  expect(names()).toEqual(["Casey", "Bo", "Avery"]);

  const downloadButton = screen.getByRole("button", {
    name: /Download (Mentors|Mentees)/,
  });
  fireEvent.click(downloadButton);
  await waitFor(() => expect(download).toHaveBeenCalledWith({}));
  const affiliation = screen.getByPlaceholderText(
    "Search by partner affiliation"
  );
  fireEvent.change(affiliation, { target: { value: "west" } });
  expect(names()).toEqual(["Avery"]);
  fireEvent.click(downloadButton);
  await waitFor(() => expect(download).toHaveBeenCalledWith({ ids: ["a"] }));
});

it("cannot start an unfiltered export when the search has no matches", async () => {
  render(<AdminAccountData />);
  await screen.findByText("Avery");
  fireEvent.change(screen.getByPlaceholderText("Search by name"), {
    target: { value: "No matches" },
  });
  const download = screen.getByRole("button", { name: /Download Mentors/ });
  fireEvent.click(download);
  expect(downloadMentorsData).not.toHaveBeenCalled();
});
