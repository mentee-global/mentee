import { renderHook } from "@testing-library/react";
import firebaseApp from "utils/fireauth";
import { getUserIdToken, login } from "utils/auth.service";
import useImagePreview from "utils/hooks/useImagePreview";

jest.mock("axios", () => ({
  create: () => ({
    post: (...args) => mockPost(...args),
  }),
}));
jest.mock("utils/fireauth", () => ({ auth: jest.fn() }));
jest.mock("utils/i18n", () => ({ language: "en-US" }));

const mockPost = jest.fn();

beforeEach(() => {
  localStorage.clear();
  mockPost.mockReset();
  firebaseApp.auth.mockReset();
});

test("login propagates a network failure and leaves the selected session alone", async () => {
  const offline = new Error("Network Error");
  mockPost.mockRejectedValueOnce(offline);
  await expect(login("mentor@example.org", "password", 1)).rejects.toBe(
    offline
  );
  expect(localStorage.getItem("role")).toBeNull();
  expect(firebaseApp.auth).not.toHaveBeenCalled();
});

test("Firebase sign-in failure restores previous role and login path", async () => {
  localStorage.setItem("role", "1");
  localStorage.setItem("login_path", "/previous");
  mockPost.mockResolvedValueOnce({
    data: { success: true, result: { token: "test" } },
  });
  const error = new Error("Firebase unavailable");
  const signInWithCustomToken = jest.fn().mockRejectedValue(error);
  firebaseApp.auth.mockReturnValue({ signInWithCustomToken });

  await expect(login("mentor@example.org", "password", 6, "/hub")).rejects.toBe(
    error
  );
  expect(signInWithCustomToken).toHaveBeenCalledWith("test");
  expect(localStorage.getItem("role")).toBe("1");
  expect(localStorage.getItem("login_path")).toBe("/previous");
});

test("successful login keeps the same response and stores the selected role", async () => {
  const data = {
    success: true,
    result: { token: "test", profileId: "profile" },
  };
  mockPost.mockResolvedValueOnce({ data });
  firebaseApp.auth.mockReturnValue({
    signInWithCustomToken: jest.fn().mockResolvedValue({}),
  });
  await expect(login(" Mentor@example.org ", "password", 1)).resolves.toEqual(
    data
  );
  expect(localStorage.getItem("role")).toBe("1");
  expect(mockPost.mock.calls[0][1].email).toBe("mentor@example.org");
});

test("a resolved anonymous auth state can still make public requests", async () => {
  const unsubscribe = jest.fn();
  firebaseApp.auth.mockReturnValue({
    currentUser: null,
    onAuthStateChanged: (onReady) => {
      Promise.resolve().then(onReady);
      return unsubscribe;
    },
  });
  await expect(getUserIdToken()).resolves.toBeNull();
  expect(unsubscribe).toHaveBeenCalledTimes(1);
});

test("profile previews preserve stored URLs and release previous blob URLs", () => {
  const create = jest.fn().mockReturnValue("blob:avatar");
  const revoke = jest.fn();
  const previous = [URL.createObjectURL, URL.revokeObjectURL];
  URL.createObjectURL = create;
  URL.revokeObjectURL = revoke;
  try {
    const { result, rerender, unmount } = renderHook(
      ({ image }) => useImagePreview(image),
      { initialProps: {} }
    );
    expect(result.current).toBeUndefined();
    rerender({ image: { url: "/stored.jpg" } });
    expect(result.current).toBe("/stored.jpg");
    expect(create).not.toHaveBeenCalled();
    const pending = new Blob();
    rerender({ image: pending });
    expect(result.current).toBe("blob:avatar");
    expect(create).toHaveBeenCalledWith(pending);
    rerender({});
    expect(result.current).toBeUndefined();
    expect(revoke).toHaveBeenCalledWith("blob:avatar");
    unmount();
  } finally {
    [URL.createObjectURL, URL.revokeObjectURL] = previous;
  }
});
